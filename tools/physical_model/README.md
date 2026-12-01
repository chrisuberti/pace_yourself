# Physical Model Development Tools

These commands support local, consented activity-data research. They are tracked
for reproducibility but are not imported or exposed by the MVP Streamlit runtime.

Raw activity streams, manifests, replay results, and checksums must remain outside
the repository. Never commit athlete data.

## Workflow

1. Fetch and classify one consenting user's activity summaries. Pass the
   application user UUID explicitly; tools never infer the most recent user:

   ```bash
   .venv/bin/python tools/physical_model/build_activity_manifest.py \
     --user-id APPLICATION_USER_UUID \
     --days 365 \
     --output /local/path/activity_manifest.csv
   ```
2. Fetch eligible aligned streams in rate-limit-aware batches:

   ```bash
   .venv/bin/python tools/physical_model/fetch_activity_streams.py \
     --user-id APPLICATION_USER_UUID \
     --manifest /local/path/activity_manifest.csv \
     --output /local/path/raw_archive_manifest.csv \
     --raw-directory /local/path/activity_streams
   ```

   Raw archival is mandatory. The checkpoint manifest records each compressed
   file's path, byte count, and SHA-256 checksum so interrupted pulls can resume
   without discarding previously fetched streams.

3. Replay archived rides without further API calls:

   ```bash
   .venv/bin/python tools/physical_model/evaluate_activity_streams.py \
     --archive-manifest /local/path/raw_archive_manifest.csv \
     --output /local/path/replay_results.csv
   ```

4. Build stop-free analysis segments:

   ```bash
   .venv/bin/python tools/physical_model/build_activity_segments.py \
     --archive-manifest /local/path/raw_archive_manifest.csv \
     --output /local/path/clean_activity_segments.csv
   ```

The full-activity pull remains local development infrastructure for the MVP.
Its purpose is to improve and validate universal physics across consented rider
datasets. Rider-specific calibration should remain a separate overlay and must
not silently redefine universal defaults.
