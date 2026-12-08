#!/usr/bin/env python3
"""Assemble and validate a WeCom evidence folder for Slinx Talk Personal Documents."""

import argparse
from collections import Counter, defaultdict
from datetime import date, datetime, time, timezone
from hashlib import sha256
import json
import os
from pathlib import Path, PurePosixPath
import re
import sys
from tempfile import NamedTemporaryFile
from types import SimpleNamespace
from zipfile import ZIP_DEFLATED, ZipFile
from zoneinfo import ZoneInfo


PNG = b"\x89PNG\r\n\x1a\n"
ZIP_DOCUMENTS = {".docx", ".docm", ".xlsx", ".xlsm", ".pptx", ".pptm", ".odt", ".ods", ".odp", ".epub", ".cdr"}
CHUNK_BYTES = 4 * 1024 ** 2


def encode(record):
    return (json.dumps(record, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n").encode()


def read_evidence(source):
    path = source / "messages.jsonl"
    if path.is_symlink():
        raise ValueError("The source messages.jsonl must be a local evidence file, not a symlink.")
    raw = path.read_bytes()
    records = [json.loads(line) for line in raw.split(b"\n") if line.strip()]
    if len(records) < 2 or not all(isinstance(record, dict) for record in records):
        raise ValueError("The evidence file needs a chat header and message objects.")
    header, *rows = records
    if (header.get("record_type") != "chat" or header.get("schema_version") != "wecom-evidence-v2"
            or not all(isinstance(header.get(key), str) and header[key].strip() for key in ("chat_id", "chat_name"))):
        raise ValueError("The source must have a wecom-evidence-v2 chat header.")
    if "slinx_personal_documents" in header:
        raise ValueError("The source is already a Personal Documents derivative. Use the original evidence folder or backup.")
    capture = header.get("capture")
    account_name = capture.get("account_name") if isinstance(capture, dict) else None
    if not isinstance(account_name, str) or not account_name.strip():
        raise ValueError("The evidence header needs a non-empty capture.account_name string.")
    ids = set()
    invalid_time_sources = []
    for row in rows:
        ident = row.get("message_id")
        if (row.get("record_type") != "message" or row.get("chat_id") != header["chat_id"]
                or not isinstance(ident, str) or not ident or ident in ids
                or type(row.get("order")) is not int or row["order"] < 0):
            raise ValueError(f"Invalid or repeated evidence message ID or order: {ident!r}.")
        ids.add(ident)
        row.pop("from_me", None)
        row.pop("source_from_me", None)
        if row.get("parent_message_id") is None and row.get("time_precision") in ("minute", "second"):
            provenance = row.get("provenance")
            if not isinstance(provenance, dict) or provenance.get("time_source") not in ("history_row", "hover"):
                invalid_time_sources.append(ident)
    if invalid_time_sources:
        raise ValueError("Expected provenance.time_source of history_row or hover for: " + ", ".join(invalid_time_sources))
    return header, rows, sha256(raw).hexdigest()


def capture_dates(header):
    capture = header.get("capture") or {}
    start, end = capture.get("started_at"), capture.get("ended_at")
    return (datetime.fromisoformat(start).date(), datetime.fromisoformat(end).date()) if start and end else None


def observed_timestamp(row, dates):
    precision = row.get("time_precision")
    if precision not in {"minute", "second"}:
        return None
    original = row.get("sent_at")
    if original:
        stamp = datetime.fromisoformat(original)
        if stamp.utcoffset() is None:
            raise ValueError(f"Recorded timestamp lacks an offset: {row['message_id']}.")
        if precision == "second":
            if not re.search(r"[T ]\d{2}:\d{2}:\d{2}", original):
                raise ValueError(f"Recorded seconds are missing: {row['message_id']}.")
            return stamp.astimezone(timezone.utc).isoformat(timespec="seconds")
        if stamp.second or stamp.microsecond:
            raise ValueError(f"Recorded minute conflicts with supplied seconds: {row['message_id']}.")
        return stamp.astimezone(timezone.utc).isoformat(timespec="minutes")
    if not row.get("timezone"):
        return None
    label = (row.get("original_time") or "").strip()
    period_pattern = r"[ap]\.?m\.?|\u4e0a\u5348|\u4e0b\u5348"
    clock_pattern = r"\d{1,2}:\d{2}"
    if precision == "second":
        clock_pattern += r":\d{2}"
    clock = re.search(
        rf"(?:(?P<prefix>{period_pattern})\s*|(?<!\S))(?P<clock>{clock_pattern})"
        rf"(?:\s*(?P<suffix>{period_pattern}))?$", label, re.IGNORECASE)
    if not clock:
        return None
    hour, *minute_and_second = map(int, clock["clock"].split(":"))
    period = clock["prefix"] or clock["suffix"]
    if period:
        hour = 0 if hour == 12 else hour
        if period.casefold().startswith("p") or period == "\u4e0b\u5348":
            hour += 12
    clock_time = time(hour, *minute_and_second)
    if row.get("calendar_date"):
        day = date.fromisoformat(row["calendar_date"])
    else:
        label_date = label[:clock.start()].strip()
        if not dates:
            return None
        candidates = set()
        for year in range(dates[0].year, dates[1].year + 1):
            for pattern in ("%Y %m/%d", "%Y %b %d", "%Y %B %d", "%Y %m\u6708%d\u65e5"):
                try:
                    candidate = datetime.strptime(f"{year} {label_date}", pattern).date()
                except ValueError:
                    continue
                if dates[0] <= candidate <= dates[1]:
                    candidates.add(candidate)
        if len(candidates) != 1:
            return None
        day = candidates.pop()
    stamp = datetime.combine(day, clock_time, tzinfo=ZoneInfo(row["timezone"]))
    if stamp.utcoffset() != stamp.replace(fold=1).utcoffset():
        return None
    return stamp.astimezone(timezone.utc).isoformat(timespec=precision + "s")


def build_tree(rows):
    by_id = {row["message_id"]: row for row in rows}
    children = defaultdict(list)
    for row in rows:
        parent = row.get("parent_message_id")
        if parent is not None and parent not in by_id:
            raise ValueError(f"Missing forwarded parent {parent!r} for {row['message_id']}.")
        children[parent].append(row)
    for siblings in children.values():
        siblings.sort(key=lambda row: row["order"])
        if len({row["order"] for row in siblings}) != len(siblings):
            raise ValueError("Sibling evidence order must be unique within a parent.")

    def descendants(parent, positions=()):
        for child in children.get(parent, ()):
            position = (*positions, child["order"])
            yield position, child
            yield from descendants(child["message_id"], position)

    top = children.get(None, [])
    inner = {row["message_id"]: list(descendants(row["message_id"])) for row in top}
    if len(top) + sum(map(len, inner.values())) != len(rows):
        raise ValueError("Forwarded rows contain a cycle or do not reach a group message.")
    return top, inner


def media_files(source, archive_extensions):
    physical, prefixes, excluded, finder_files = {}, {}, [], []
    media = source / "media"
    if media.is_symlink():
        raise ValueError("The source media directory is a symlink.")
    for path in sorted(media.rglob("*")):
        relative = path.relative_to(source).as_posix()
        if path.is_symlink():
            raise ValueError(f"Symbolic links are not valid media: {relative}.")
        if path.is_dir():
            continue
        if not path.is_file():
            raise ValueError(f"Unsupported special file: {relative}.")
        if path.name == ".DS_Store" or path.name.startswith("._"):
            finder_files.append(relative)
            continue
        suffix = path.suffix.casefold()
        with path.open("rb") as stream:
            prefix = stream.read(262)
        archive_magic = (prefix.startswith((b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08", b"7z\xbc\xaf\x27\x1c",
                                            b"Rar!\x1a\x07", b"\x1f\x8b", b"BZh", b"\xfd7zXZ\x00"))
                         or prefix[257:262] == b"ustar")
        if suffix in archive_extensions or (archive_magic and suffix not in ZIP_DOCUMENTS):
            excluded.append(relative)
            continue
        physical[relative] = path
        prefixes[relative] = prefix
    return physical, prefixes, excluded, finder_files


def attachments(row, physical):
    by_path = {}
    for item in row.get("media", []):
        preview, copy = item.get("preview") or {}, item.get("import_copy") or {}
        part_types = [(item.get("attachment_path"), "original", item),
                      (preview.get("path"), preview.get("kind") or "preview", preview),
                      (copy.get("path"), "import_copy", copy),
                      (item.get("slinx_path"), "archive_copy", {})]
        for path, kind, evidence in part_types:
            if path not in physical:
                continue
            digest = evidence.get("sha256")
            length = evidence.get("size_bytes")
            if path in by_path:
                prior = by_path[path]
                for name, value in (("digest", digest), ("length", length)):
                    if value is not None:
                        prior[name].add(value)
                continue
            if item.get("attachment_status") == "derived_first_frame" and kind == "original":
                kind = "video_first_frame"
            by_path[path] = {"source": item, "kind": kind, "digest": {digest} if digest is not None else set(),
                             "length": {length} if length is not None else set()}
    return by_path


def attachment_label(path, source, kind, prefix, message_type):
    actual = PurePosixPath(path)
    basename = (source.get("attachment_name") or actual.name).replace("\\", "/").rsplit("/", 1)[-1] or actual.name
    extension = actual.suffix
    if prefix.startswith(PNG):
        extension = ".png"
    elif prefix.startswith(b"\xff\xd8\xff") and extension.casefold() not in {".jpg", ".jpeg"}:
        extension = ".jpg"
    label = {"video_first_frame": "Video first frame", "video_cover": "Video cover", "import_copy": "Import copy"}.get(kind)
    if label is None and kind not in {"original", "archive_copy"}:
        label = "Video preview" if message_type == "video" else "Preview"
    stem = PurePosixPath(basename).stem
    if label:
        return f"{stem} ({label}){extension}"
    return stem + extension if extension and PurePosixPath(basename).suffix.casefold() != extension.casefold() else basename


def quote_context(quote):
    if not quote:
        return ""
    source = ", ".join(str(quote[key]) for key in ("quoted_author_name", "quoted_original_time") if quote.get(key))
    return f"Quote source: {source}" if source else ""


def child_caption(position, row, children_media):
    where = ".".join(map(str, position))
    author = row.get("sender_name") or "sender not recorded"
    when = row.get("original_time") or "time not recorded"
    text = row.get("text") or f"[{row.get('message_type', 'unknown type')}]"
    lines = [f"Forwarded item {where} (original author: {author}, displayed time: {when}): {text}"]
    quote = row.get("reply_to") or {}
    if context := quote_context(quote):
        lines.append(context)
    if quote.get("quoted_text"):
        lines.append(f"Quoted text: {quote['quoted_text']}")
    for path in children_media:
        lines.append(f"Attachment: {path}")
    return "\n".join(lines)


def make_rows(evidence, physical, prefixes, dates, account_name):
    top, inner = build_tree(evidence)
    output, unplaced, top_by_id, expected = [], [], {}, defaultdict(lambda: {"digest": set(), "length": set()})
    source_ids = {row["message_id"] for row in evidence}
    for original in top:
        ident = original["message_id"]
        related = inner[ident]
        timestamp = observed_timestamp(original, dates)
        if timestamp is None:
            unplaced.extend([original, *(row for _, row in related)])
            continue
        media = attachments(original, physical)
        children_media = [(position, row, attachments(row, physical)) for position, row in related]
        row = dict(original, row_id=len(output) + 1, sent_at=timestamp, source_sent_at=original.get("sent_at"),
                   from_me=original.get("sender_name") == account_name)
        if not row.get("sender_name"):
            row["source_sender_name"] = original.get("sender_name")
            row["sender_name"] = "WeCom system" if original["message_type"] == "system" else "Sender not recorded"
        captions = [entry for entry in (original.get("media_caption"), quote_context(original.get("reply_to"))) if entry]
        if related:
            row["forwarded_messages"] = [child for _, child in related]
            captions.extend(child_caption(position, child, refs) for position, child, refs in children_media)
        if not any((row.get("text"), captions, media)):
            captions.append(f"[{row['message_type']}, original record retained]")
        if captions:
            row["media_caption"] = "\n".join(captions)
        top_by_id[ident] = row
        output.append(row)

        for position, owner, files in [((), original, media), *children_media]:
            for path, item in files.items():
                label = attachment_label(path, item["source"], item["kind"], prefixes[path], owner.get("message_type"))
                fields = {"attachment_status": "exported", "attachment_path": path, "attachment_name": label,
                          "attachment_asset_kind": item["kind"]}
                if not position and not row.get("attachment_path"):
                    row.update(fields)
                else:
                    child_id = owner["message_id"]
                    fingerprint = sha256(f"{child_id}\0{path}".encode()).hexdigest()[:24]
                    key = f"{ident}/attachment/{fingerprint}"
                    if key in source_ids or len(key) > 240:
                        raise ValueError(f"Generated attachment ID overlaps a source ID or is too long: {key}.")
                    caption = "[Additional file from the same message]"
                    if position:
                        author = owner.get("sender_name") or "not recorded"
                        when = owner.get("original_time") or "not recorded"
                        caption = f"[Forwarded attachment, original author: {author}, displayed time: {when}]"
                    output.append({"row_id": len(output) + 1, "message_id": key, "source_message_id": child_id,
                                   "parent_message_id": ident, "sent_at": timestamp, "from_me": row["from_me"],
                                   "original_time": row.get("original_time"), "calendar_date": row.get("calendar_date"),
                                   "timezone": row.get("timezone"),
                                   "sender_id": row.get("sender_id"), "sender_name": row["sender_name"], "text": None,
                                   "media_caption": caption, "message_type": "attachment", "reply_to": None,
                                   "source_attachment": item["source"], **fields})
                for field in expected[path]:
                    expected[path][field].update(item[field])

    for row in top_by_id.values():
        if quote := row.get("reply_to"):
            quote = dict(quote)
            quote.pop("row_id", None)
            target = top_by_id.get(quote.get("message_id"))
            if target is not None and quote.get("status") == "matched":
                quote["row_id"] = target["row_id"]
            row["reply_to"] = quote
    if len({row["message_id"] for row in output}) != len(output):
        raise ValueError("Generated attachment message IDs are not unique.")
    return output, unplaced, top_by_id, expected


def write_zip(scratch, prefix, lines, physical, expected):
    with ZipFile(scratch, "w") as output:
        output.writestr(f"{prefix}/messages.jsonl", b"".join(lines), compress_type=ZIP_DEFLATED)
        if not physical:
            output.writestr(f"{prefix}/media/", b"")
        for relative, path in physical.items():
            checksum, size = sha256(), 0
            with path.open("rb") as source, output.open(f"{prefix}/{relative}", "w") as member:
                while chunk := source.read(CHUNK_BYTES):
                    checksum.update(chunk)
                    size += len(chunk)
                    member.write(chunk)
            recorded = expected.get(relative)
            if recorded and ((recorded["digest"] and recorded["digest"] != {checksum.hexdigest()})
                             or (recorded["length"] and recorded["length"] != {size})):
                raise ValueError(f"Attachment bytes do not match recorded hash or size: {relative}.")


def pack(repo, source, output):
    if output.suffix != ".zip":
        raise ValueError("The output path must end in .zip.")
    if not (repo / "backend" / "app" / "rag" / "chat.py").is_file():
        raise ValueError(f"The Slinx Talk Personal Documents parser was not found in {repo}.")
    sys.path.insert(0, str(repo / "backend"))
    from app.rag.chat import Bundle, MAX_EXTRACTED_ATTACHMENT_BYTES, MAX_MEMBER_BYTES, _render
    from app.rag.formats import MAX_CHAT_ARCHIVE_BYTES, MAX_CHAT_LINE_BYTES, MAX_CHAT_JSONL_BYTES, NESTED_ARCHIVES, supported
    from app.rag.source_registry import chat_entries
    from app.rag.uploads import configured_limit

    if output.exists() or output.is_symlink():
        raise ValueError(f"Output already exists: {output}.")
    if output.is_relative_to(source / "media"):
        raise ValueError("Place the output outside the evidence media directory.")
    header, evidence, raw_digest = read_evidence(source)
    account_name = header["capture"]["account_name"]
    physical, prefixes, excluded, finder_files = media_files(source, NESTED_ARCHIVES)
    rows, unplaced, top, expected = make_rows(evidence, physical, prefixes, capture_dates(header), account_name)
    if not rows:
        raise ValueError("No top-level message has a verified timestamp. The source evidence was left in place.")
    raw_top_count = sum(row.get("parent_message_id") is None for row in evidence)
    time_source_rows = Counter(top[row.get("parent_message_id") or row["message_id"]]["provenance"]["time_source"]
                               for row in rows)
    report = {"source_archive": source.name, "source_evidence_jsonl_sha256": raw_digest,
              "account_name": account_name, "from_me_rows": sum(row["from_me"] for row in rows),
              "time_source_rows": time_source_rows,
              "original_record_count": len(evidence), "timed_top_level_count": len(top),
              "forwarded_record_count": len(evidence) - raw_top_count,
              "non_timed_top_level_count": raw_top_count - len(top),
              "supplementary_attachment_row_count": len(rows) - len(top),
              "media_paths_included": len(physical), "media_paths_linked_to_timed_messages": len(expected),
              "unplaced_records": unplaced,
              "media_without_imported_message_reference": sorted(physical.keys() - expected.keys()),
              "nested_archives_retained_in_source_only": excluded, "finder_metadata_excluded": finder_files,
              "timing_note": "Verified source time precision is preserved. Unplaced raw records are in this header. Attachment rows use their outer post time and label forwarded provenance."}
    if "segment" in header:
        report["source_segment"] = header.pop("segment")
    header["slinx_personal_documents"] = report
    lines = [encode(record) for record in [header, *rows]]
    for index, line in enumerate(lines):
        if len(line) > MAX_CHAT_LINE_BYTES:
            label = "Chat header including unplaced raw records" if index == 0 else f"Message {rows[index - 1]['message_id']}"
            raise ValueError(f"{label} exceeds the application's {MAX_CHAT_LINE_BYTES:,}-byte line limit. No records were dropped.")
    if sum(map(len, lines)) > MAX_CHAT_JSONL_BYTES:
        raise ValueError(f"messages.jsonl exceeds the application's {MAX_CHAT_JSONL_BYTES:,}-byte limit.")
    prefix = "WeCom_" + (re.sub(r"[^A-Za-z0-9_.-]+", "-", header["chat_id"])[:160].strip(".-") or raw_digest[:24])
    upload_limit = configured_limit()
    with NamedTemporaryFile(dir=output.parent, prefix=".wecom-personal-documents-", delete=False) as temporary:
        scratch = Path(temporary.name)
    try:
        write_zip(scratch, prefix, lines, physical, expected)
        with Bundle(scratch) as bundle:
            [chat] = bundle.chats()
            parsed_ids = {message.id for message in chat.messages}
            if (chat.channel != "wecom" or chat.id != header["chat_id"] or chat.segment is not None
                    or parsed_ids != {row["message_id"] for row in rows}):
                raise ValueError("Local parser did not recover every expected message in the WeCom namespace.")
            people = {str(msg.data["sender_id"]): msg.data["sender_name"] for msg in chat.messages if msg.data["sender_id"] is not None}
            owner_name = "Validation owner"
            if not all(_render(message, people, owner_name) for message in chat.messages):
                raise ValueError("At least one imported message would not render.")
            linked = [message for message in chat.messages if message.exported]
            supported_media = {}
            for message in linked:
                data = message.data
                member = bundle.attachment_member(chat, data["attachment_path"])
                if supported(data["attachment_name"]):
                    supported_media[member.filename] = member.file_size
            entries = chat_entries(SimpleNamespace(id="validate-only", talk_export=None), bundle, chat, owner_name)
            if sum(bool(entry.position) for entry in entries) != len(linked):
                raise ValueError("Local parser dropped at least one expected attachment reference.")
        with ZipFile(scratch) as archive:
            if bad := archive.testzip():
                raise ValueError(f"ZIP CRC mismatch: {bad}.")
            expanded_bytes = sum(member.file_size for member in archive.infolist())
            archive_bytes = scratch.stat().st_size
        os.link(scratch, output)
    finally:
        scratch.unlink(missing_ok=True)
    linked_supported_bytes = sum(supported_media.values())
    result = {key: value for key, value in report.items() if key not in {"unplaced_records", "timing_note"}}
    return {**result, "output": str(output),
            "output_rows": len(rows), "unplaced_record_count": len(unplaced),
            "local_format_validation": "passed", "archive_bytes": archive_bytes, "expanded_bytes": expanded_bytes,
            "max_media_member_bytes": max((path.stat().st_size for path in physical.values()), default=0),
            "receiver_limits": {"configured_local_upload_bytes": upload_limit, "expanded_bytes": MAX_CHAT_ARCHIVE_BYTES,
                                "per_member_bytes": MAX_MEMBER_BYTES, "render_attachment_bytes": MAX_EXTRACTED_ATTACHMENT_BYTES,
                                "within_configured_local_upload_limit": archive_bytes <= upload_limit,
                                "linked_supported_attachment_bytes": linked_supported_bytes,
                                "linked_supported_bytes_within_render_limit": linked_supported_bytes <= MAX_EXTRACTED_ATTACHMENT_BYTES,
                                "deployed_receiver_verified": False, "upload_or_indexing_run": False}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", type=Path, help="Slinx Talk checkout containing backend/app/rag/chat.py")
    parser.add_argument("source_dir", type=Path, help="Evidence folder with root messages.jsonl and media/")
    parser.add_argument("output", type=Path, help="Path to a new .zip file for upload.")
    args = parser.parse_args()
    try:
        output = args.output.parent.resolve() / args.output.name
        summary = pack(args.repo.resolve(), args.source_dir.resolve(strict=True), output)
    except (ImportError, OSError, ValueError) as exc:
        parser.exit(1, f"{parser.prog}: {exc}\n")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
