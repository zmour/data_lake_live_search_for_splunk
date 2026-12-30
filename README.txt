# Data Lake Live Search for Splunk

*S3 · Azure Blob / ADLS Gen2 · Google Cloud Storage · S3-compatible · Athena · BigQuery · Snowflake*

Search, explore and alert on logs that sit in cloud storage and data lakes **without indexing them**. The search head reads the files or tables at search time, so reading does not count toward your ingest license. When something is worth keeping, send it to an index on request.

Sources: Amazon S3, S3-compatible storage (MinIO, Wasabi, Cloudflare R2, OCI, Backblaze B2, IBM COS, Alibaba OSS, DigitalOcean Spaces), Azure Blob Storage and ADLS Gen2, Google Cloud Storage, AWS Athena (Glue catalog), Google BigQuery and Snowflake.

## How it works
1. **Sources.** The app reuses the connections already configured on this search head, read only:
   - Splunk Add-on for AWS: accounts (access key or EC2 instance role) and IAM roles (S3 and Athena).
   - Splunk Add-on for Microsoft Cloud Services: storage accounts (key or SAS) and Azure app accounts (service principal).
   - Splunk Add-on for Google Cloud Platform: service-account credentials (Cloud Storage and BigQuery).
   - Splunk DB Connect: Snowflake connections (queries run through `dbxquery`).
   The **Sources** page shows, for each add-on, whether it is installed and enabled, how many connections it holds and how many the app can actually read (with the reason when it cannot, for example a role without `list_storage_passwords`). Tick the source types and connections the Explore tree should show. **Add connection** opens a form per source with its authentication methods:
   | Source | Methods |
   |---|---|
   | AWS S3 | access key (+ session token), assume IAM role (from a key, an add-on account or the instance profile, external ID supported), instance profile (EC2/ECS), web identity (EKS IRSA) |
   | S3-compatible | access key, with endpoint presets (MinIO, Wasabi, Cloudflare R2, OCI, Backblaze B2, IBM COS, Alibaba OSS, DigitalOcean Spaces, Ceph) and path-style addressing |
   | Azure Blob / ADLS Gen2 | storage account key, SAS, service principal (secret or certificate), managed identity, connection string; public, Government or China cloud |
   | Google Cloud Storage | service account key, HMAC keys, attached service account (GCE/GKE) |
   | AWS Athena | an AWS connection, work group, results location |
   | Google BigQuery | service account key, a Google connection, attached service account |
   | Snowflake | DB Connect connection, key pair (JWT), OAuth token |
   Secrets are stored encrypted in Splunk (storage/passwords) and never shown again. **Save and test** reports the service's own error and a hint (wrong region, path-style, expired token, missing permission, proxy…). Each connection can limit the buckets, containers, datasets or schemas it shows; plain names are used as given, so a bucket can be read without the right to list buckets.
2. **Explore.** One tree for every origin: source type › account › bucket, container, dataset or schema › folder › file or table. Click any level to scope the search. Search with keywords or `field=value`, or switch to SPL. Filter on failures, read a histogram by source, open an event to see its fields, and use the **Fields** and **Origins** panels to drill down.
3. **Alerts.** A 6-step wizard (origin, detection templates per source, schedule, trigger, actions, review) creates ordinary scheduled saved searches. Every alert action installed on the stack is offered (email, webhook, log event, lookup, ES findings and risk, SOAR, ServiceNow, Teams, Slack, PagerDuty…). **Test now** runs a dry run of the exact window.
4. **Delivery delay.** Cloud providers deliver log files a few minutes late. The default delay is **5 minutes** (Settings › General): alerts read `earliest=-(delay+window)`, `latest=-delay`, so a late file is never skipped between two runs.
5. **AI assistant.** The dock at the bottom of Explore answers questions on the events in view. By default it uses the **Splunk AI Toolkit** default LLM (`| ai`), when the toolkit is installed. You can set your own model in Settings › AI assistant: OpenAI-compatible endpoints (OpenAI, Ollama, LM Studio, vLLM), Azure OpenAI, Anthropic or Amazon Bedrock. IP addresses, e-mail addresses and 12-digit account IDs are masked before anything leaves Splunk (on by default).
6. **Index on request.** **Send to an index** runs a dry run by default (counts only); the apply mode uses `collect` and records the files in the `s3_indexed_files` KV store collection. Indexed data counts toward your ingest license.

Read results live only in the search job and expire with it. The app log (`data_lake_live_search_for_splunk.log`) holds metadata only (account, root, key, errors), never file content.

## Commands
| Command | Returns |
|---|---|
| `\| livesources [provider=<p>] [test=true]` | connections found on the search head and where they come from; `test=true` checks each one |
| `\| livels provider=<p> account=<a> [root=<r>] [prefix=<p>] [match=<text>]` | roots, folders and files (object storage) or tables (Athena, BigQuery, Snowflake) |
| `\| livesearch [provider=<p>] [account=<a>] [root=<r>] [prefix=<p>] [file=<text>] [delay=<min>]` | the events of every matching file; wildcards allowed, every option optional |
| `\| livequery provider=athena\|bigquery\|snowflake account=<a> table=<db.table> [time_field=<f>] [limit=<n>]` | table rows filtered by the search time range (read-only `query=` also accepted) |
| `\| liveai question="<text>"` | an answer from the AI Toolkit or your model |
| `\| s3accounts`, `\| s3buckets`, `\| s3ls`, `\| s3cat` | the 1.0 commands, kept unchanged |

Every event carries `live_provider`, `live_account`, `live_root` and `live_key`, and `source` is the object URL (`s3://`, `azblob://`, `gs://`, `athena://`…), so you can filter with `| search live_root=...` or `| stats count by source`.

Options and defaults (Settings › General): `max_files` 100, `max_events` 10000, `max_mb` per file 50, `workers` 8 (parallel downloads), `max_roots` 25 per connection, Athena work group `primary`.

Detected sourcetypes: `aws:cloudtrail`, `aws:cloudwatchlogs:vpcflow`, `aws:elb:accesslogs`, `aws:cloudfront:accesslogs`, `aws:waf`, `google:gcp:audit`, `mscs:nsg:flow`, `_json`, otherwise `aws:s3`.

## Performance
- Date folders and dates in file names (`2026/12/30/`, `dt=2026-12-30/`, `y=2026/m=12/d=30/h=10/`, `20261230T1000Z`) restrict listing to the search period: other folders are never opened.
- Listing and downloads run in parallel (`workers`), newest files first, with the `max_files` and `max_mb` caps.
- The tree loads one level at a time and caches it in the page.

## Requirements
- Splunk Enterprise or Splunk Cloud Platform, on the search head; Python 3.
- The search head must reach the provider APIs over HTTPS, directly or through the configured proxy.
- Roles: `list_storage_passwords` to read secrets; to index, the right to run `collect` into the target index; Splunk AI Toolkit's `apply_ai_commander_command` to use `| ai`.
- Read-only permissions:
```
AWS:   s3:ListAllMyBuckets, s3:ListBucket, s3:GetBucketLocation, s3:GetObject (+ kms:Decrypt), sts:AssumeRole on the role
       Athena: athena:StartQueryExecution, GetQueryExecution, GetQueryResults; glue:GetDatabases, GetTables, GetTable; s3 on the results location
Azure: Storage Blob Data Reader, or an account key / SAS with read and list
GCP:   roles/storage.objectViewer; BigQuery: roles/bigquery.dataViewer + roles/bigquery.jobUser
Snowflake: a DB Connect connection whose role can read the tables
```

## Limits
- Reading happens on the search head: made for hours or days of logs, not terabytes.
- Archive tiers (Glacier, Deep Archive, Azure Archive) are reported, not read.
- Parquet files are read through Athena, BigQuery or Snowflake tables, not directly.
- Accounts that use an instance role or managed identity are not supported; use a key, a role or a service principal.

## Support
Developer: Ali Zemour, ali.zemour@gmail.com. Amazon S3, AWS and Athena are trademarks of Amazon.com, Inc. or its affiliates. Azure is a trademark of Microsoft. Google Cloud and BigQuery are trademarks of Google LLC. Snowflake is a trademark of Snowflake Inc. Splunk is a trademark of Splunk LLC. This app is not affiliated with or endorsed by these companies.
