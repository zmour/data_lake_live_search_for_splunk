<p align="center"><img src="docs/icon.png" width="120" alt="Data Lake Live Search for Splunk icon"></p>

# Data Lake Live Search for Splunk

*S3 · Azure Blob / ADLS Gen2 · Google Cloud Storage · S3-compatible · Athena · BigQuery · Snowflake*

Search, explore and alert on logs that sit in cloud storage and data lakes **without indexing them**. The Splunk search head reads the files or tables at search time, so reading does not count toward your ingest license. When something is worth keeping, send it to an index on request.

**Zero ingestion. Zero indexing. Zero extra services:** no AWS Glue, no crawler, no external tables to create on AWS, Azure or Google Cloud. Raw log files are read as they are.

![Explore every cloud in one tree](docs/screenshots/explore.jpg)

## Download

- **Latest release:** [Releases](https://github.com/zmour/data_lake_live_search_for_splunk/releases/latest) → `data_lake_live_search_for_splunk-<version>.tgz`
- **Splunkbase:** https://splunkbase.splunk.com/app/10955 (waiting for Splunk's validation)

Install it like any Splunk app: *Apps › Manage Apps › Install app from file* on Splunk Enterprise, or as a private app on Splunk Cloud. The app ID is `s3_live_search_for_splunk`, so it upgrades the earlier S3 Live Search for Splunk in place.

## Supported sources

| Source | Read as | Connection reused from |
|---|---|---|
| Amazon S3 | files | Splunk Add-on for AWS (accounts and IAM roles) |
| S3-compatible: MinIO, Wasabi, Cloudflare R2, Oracle OCI, Backblaze B2, IBM COS, Alibaba OSS, DigitalOcean Spaces | files | app Settings (endpoint + key) |
| Azure Blob Storage, ADLS Gen2 | files | Splunk Add-on for Microsoft Cloud Services (key, SAS or service principal) |
| Google Cloud Storage | files | Splunk Add-on for Google Cloud Platform |
| AWS Athena (Glue catalog you already have) | tables | Splunk Add-on for AWS |
| Google BigQuery | tables | Splunk Add-on for Google Cloud Platform |
| Snowflake | tables | Splunk DB Connect |

Nothing to configure when one of these add-ons is already set up on the search head. Their proxy settings are reused too.

## Features

- **Explore:** one tree (source › account › bucket / container / dataset › folder › file or table), keywords, `field=value` or SPL, histogram, fields and origins panels, failures filter.
- **Alerts:** a 6-step wizard that creates ordinary scheduled searches on live storage, with every alert action installed on the stack (email, webhook, ServiceNow, Teams, Slack, ES findings and risk, SOAR, PagerDuty…) and a dry run of the exact window. The 5-minute cloud delivery delay is built in (`earliest=-(delay+window)`, `latest=-delay`).
- **AI assistant:** asks the Splunk AI Toolkit default LLM (`| ai`) about the events in view, or your own model (OpenAI-compatible, Azure OpenAI, Anthropic, Amazon Bedrock). IPs, e-mails and account IDs are masked first.
- **Index on request:** dry run by default, then `collect` into the index you choose; indexed files are tracked in a KV store collection.
- **Fast:** date folders and file names restrict listing to the search period, downloads run in parallel, the tree loads one level at a time.

![Bucket and folder scope](docs/screenshots/explore-folder.jpg)
![Alerts on live storage](docs/screenshots/alerts.jpg)
![AI assistant](docs/screenshots/ai-assistant.jpg)
![Sources detected from installed add-ons](docs/screenshots/sources.jpg)

## Commands

| Command | Returns |
|---|---|
| `\| livesources [provider=<p>] [test=true]` | connections found on the search head |
| `\| livels provider=<p> account=<a> [root=<r>] [prefix=<p>]` | roots, folders, files or tables |
| `\| livesearch [provider=<p>] [account=<a>] [root=<r>] [prefix=<p>] [file=<text>] [delay=<min>]` | events of every matching file (wildcards allowed) |
| `\| livequery provider=athena\|bigquery\|snowflake account=<a> table=<db.table>` | table rows filtered by the time range |
| `\| liveai question="<text>"` | an answer from the AI Toolkit or your model |

See [README.txt](README.txt) for options, permissions and limits.

## Good to know

Reading runs on the search head (SVC on Splunk Cloud workload pricing) and your cloud provider may bill requests or egress. It is made for hours or days of logs, not for scanning terabytes.

## License

Apache 2.0 — see [LICENSE](LICENSE). Author: Ali Zemour (ali.zemour@gmail.com).

Amazon S3, AWS and Athena are trademarks of Amazon.com, Inc. or its affiliates. Azure is a trademark of Microsoft. Google Cloud and BigQuery are trademarks of Google LLC. Snowflake is a trademark of Snowflake Inc. Splunk is a trademark of Splunk LLC. This project is not affiliated with or endorsed by these companies.
