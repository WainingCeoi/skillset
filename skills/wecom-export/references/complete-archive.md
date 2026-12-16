# Complete archives and media compression

Use this guide for long date ranges or groups with many attachments. Combine all capture sessions into one ZIP. Include only `messages.jsonl` and `media/` inside the group folder.

## Completeness and storage

- A complete export covers the messages and quotation evidence in the requested range and the attachments required by the retention policy. Report videos represented only by a first frame separately from full videos. A compressed copy may differ byte for byte from its original. Trace each attachment to its message and locate the original in the existing source archive or staging area. Compression must preserve the original text, sender, and timestamp precision.
- The default output is `~/Downloads/data/WeCom_<group-id>-<start-date>-<end-date>.zip`. Keep the source JSONL, reports, and capture evidence in the working area. To reuse a source archive, stage its original evidence folder first. Choose a separate output path.
- The ZIP contains `WeCom_<group-id>/messages.jsonl` and `WeCom_<group-id>/media/`, using the stable group ID. Store attachment bytes as files with relative paths beginning with `media/`. Keep base64 media out of the JSONL.
- Preserve source records, parent-child relationships, file associations, and missing attachment statuses during capture. Temporary storage is suitable for the records and checks. See [Forwarded messages and source references](forwarded-evidence.md).
- Count attachments with unknown provenance, unavailable attachments, and files missing locally as missing. Report coverage of the requested range and recovery of originals separately.

## Compression order and quality limits

Verify each file's source and message association first. Then apply lossless optimization and compress media copies as appropriate. Measure the finished ZIP. A single compression ratio cannot guarantee legibility or video quality across files. Check each copy and describe any lossy conversion accurately.

| Content | Allowed processing | Preserve and verify |
| --- | --- | --- |
| Messages, quotations, timestamps, senders | Lossless ZIP compression only | Keep the full original wording, language, line breaks, and emoji. Retain each message even if another has identical text. |
| Ordinary photos | Try lossless optimization first, then test copies with progressively lower quality settings or resolution | Verify each photo against its message, including orientation, aspect ratio, the entire frame, recognizable content, and color appearance. |
| Images with small print, dimensions, specifications, prices, or barcodes, plus design artwork and images with critical colors or textures | Prefer the original or lossless optimization. Use a lossy copy only after checking that all critical information survives. | Inspect the smallest text, numbers, markings, and details. Where verification is inconclusive, use the original. Avoid blanket resizing. |
| Videos | Export the [first frame as a PNG](#video-first-frame) by default. Retain the full video when explicitly requested. | Preserve the video message and first-frame provenance. For a full video, check duration, orientation, audio tracks, and both ends. |
| Animated images | Save directly or optimize losslessly | Preserve the animation. |
| PDF, AI, PSD, Office, compressed archives, and other documents | Preserve original files and use lossless ZIP compression. Nested archives retain their bytes in the source archive and their source record in the ZIP. | Verify the original filename, version, exact bytes, and ability to open the file. Preserve design structure, page count, and embedded content. Avoid rasterization and screenshot substitutes. |

1. Store each original once. An unconverted original can go directly in `media/`. For a compressed copy, the corresponding original can be checked in the staging area's `originals/`, subject to the default first-frame policy for videos. Give files with the same name separate safe paths and retain their original names independently. Attachments in one batch may share a media file only when both the SHA-256 and byte content match. Preserve every message's reference. Visual similarity, identical names, or images at different resolutions do not justify automatic merging. Deduplicate source messages independently of file bytes.
2. Optimize images with a deterministic local encoder. Preserve the original image without generative redrawing, inpainting, or OCR reconstruction. Keep the full frame, visibility, and colors intact. Do not add watermarks. Preserve the displayed orientation when processing orientation metadata and retain color profiles needed for critical colors. For each converted image, check decoding, dimensions, aspect ratio, and orientation. Compare recognizable content with the original, enlarging critical text and product details.
3. When the user requests full videos, first inspect the original resolution, orientation, total duration, audio tracks, and intended use. Try progressively lower bitrates or resolutions from the original while the image remains legible and audio intelligible. Increase quality or keep the original for small text, structures, movement, or product details. Preserve the full sequence, audio, playback speed, and duration. A size budget never justifies clipping the video, reducing it to selected frames, muting it, or speeding it up. Check complete decoding and the tracks, then inspect the picture and sound at the beginning, middle, end, and critical moments. Distinguish minor container or audio-padding differences caused by encoding from actual truncation. Any lost content fails the check, however small the timing difference.
4. Generate each candidate from the original to avoid repeated lossy compression. Choose a smaller version that passes inspection. Revert if it grows, blurs important details, alters colors, or introduces audio defects. Stop at the quality limit even if the size target remains out of reach.
5. For each accepted copy, record the message ID, original relative path and filename, original SHA-256 and byte count, copy path and its SHA-256 and byte count, conversion tool and parameters, resolution, video duration, audio track checks, and completed manual or visual checks. Store these details in the supported attachment metadata or delivery notes and identify the file as a compressed copy. Use only roles and fields supported by the format. If it assigns the primary media item a role named for an original, clarify in the provenance that this item contains converted bytes.

## Video first frame

- Prefer a local video whose association with the message has been verified. If a local decoder is available, read only the first frame in presentation order. For example, use FFmpeg with `-map 0:V:0 -frames:v 1` to output PNG. Preserve orientation and aspect ratio. Temporarily download an individual video only when necessary and available. Remove the temporary copy created for extraction and preserve existing files and archives.
- If the local file is unavailable, pause the WeCom player at the actual beginning and capture the video region. Use `video_first_frame` only for a confirmed first frame. If only the matching cover is available, use `video_cover`. Omit images whose provenance cannot be verified. Keep the first frame even when it is blank.
- Save the PNG in `media/`. Check that it decodes and verify its orientation, image content, and message association. Record the method, any verifiable frame time, original video filename, message ID, and the PNG's SHA-256 and size. Leave unknown duration or frame time empty. If a first frame is unavailable, continue the export and explain why. Count cover-only results separately. This mode requires neither full decoding, audio track validation, nor permanent storage of the complete video.
- Mark the PNG as a derived preview. The frame documents only what it visibly shows. Record coverage of moving images and audio separately. See [Archived messages](forwarded-evidence.md#archived-messages).

## Size targets

Preserve completeness and quality ahead of compression ratio.

| Item | Target maximum | Measurement |
| --- | --- | --- |
| Complete ZIP | 2 GiB (2,147,483,648 bytes) | Measure the actual size of the single finished ZIP, including messages, media, and ZIP overhead. |
| Individual video, image, or file | 512 MiB (536,870,912 bytes) | Measure the attachment's uncompressed bytes inside the ZIP. For a compressed copy, measure the final copy. |

The 512 MiB per-attachment target excludes originals in existing source archives and staging. Measure the ZIP's total expanded size separately.

1. Before compression, count messages and attachments across the requested range, measure the total original size and largest attachment, and identify large media. Allocate compression against the whole ZIP budget. Verify the result on the finished archive even when a short sample or month count was used in planning.
2. Apply the quality checks above and aim to keep the whole ZIP and each attachment within their respective targets. Allow roughly 5% headroom in the ZIP where quality permits. Preserve critical text, product details, and video content even if they consume the headroom. Check final file sizes in bytes.
3. If the ZIP still exceeds 2 GiB or an attachment exceeds 512 MiB at acceptable quality, preserve the captured content. Mark the delivery notes "Exceeds export size target" and give measured sizes, affected attachments, and reasons. Keep the ZIP self-contained and in one piece, with no splitting, multipart volumes, omitted messages or attachments, shortened video, or dependencies on files in an older archive to reduce size. Report each document that exceeds 512 MiB when expanded, even if it compresses well inside the ZIP. Preserve document structure.
4. Report the size targets in bytes, the ZIP's actual and expanded sizes, the largest attachment, and each attachment over its target. List any additional limits supplied by the user and check them separately.

## Packaging and validation

- Run `scripts/pack_archive.py` as described in [the skill](../SKILL.md). Use an unused output path ending in `.zip`. The script streams attachments into a temporary ZIP and publishes it only after local validation.
- Check the archive summary against the source. Compare group messages, forwarded items, quotations, and attachment associations. Review records without verified timestamps in `archive_summary.unplaced_records`. Report any unlinked files and missing originals separately.
- Verify the JSONL, attachment paths, recorded hashes and sizes, and ZIP integrity. These checks establish file integrity. Review message coverage and media content against the capture evidence separately.

### Legacy manifest archives

Only use `python3 scripts/finish.py REPO STAGING [NEW_OUTPUT]` for an explicit request to produce the older manifest layout. This path requires a compatible local parser with `app.dev_chat_archive` and `app.dev_chat_contract` under `REPO/backend/`. Use its Python environment and a staging copy containing `manifest.json`, `messages.jsonl`, `source-messages.jsonl`, and the referenced files.

For this layout only, keep `from_me` in each source message. On the staging copy, name each message's batch mapping `archive_ref` with `batch_id` and `message_id`. Use `archive_path` for the corresponding packaged attachment. The output folder contains `archive.zip`, source records, supporting files, and a validation report.
