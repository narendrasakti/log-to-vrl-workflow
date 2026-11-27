---
description: Wazuh-only Vector parser/template convention, based on wazuh-microsoft-365
---

# Wazuh-only Vector Parser Template Reference

## Scope

Use this for parsers whose Vector output is sent to Wazuh/OpenSearch, not the normal ECS/snake_case parser workflow.

Canonical example:

- `vrl-parsers/wazuh-microsoft-365/wazuh-microsoft-365.vrl`
- `vrl-parsers/wazuh-microsoft-365/index-template-wazuh-microsoft-365.json`

## Folder/name convention

Use consumer+source folder naming:

```text
vrl-parsers/wazuh-{source}/
├── wazuh-{source}.vrl
└── index-template-wazuh-{source}.json
```

Examples:

```text
vrl-parsers/wazuh-microsoft-365/
vrl-parsers/wazuh-google-workspace/
vrl-parsers/wazuh-fortigate/
```

Reason: output contract is Wazuh-specific, so it must not be confused with standard source parser workflow.

## Parser output contract

Wazuh-only parser rules:

1. Do not map to ECS.
2. Do not snake_case vendor payload keys unless the source already uses it.
3. Preserve raw vendor casing under a vendor namespace.
4. Keep `event.original` until final sink wrapper decides whether to remove/wrap it.
5. Add `parser_version = "wazuh-{source}-1.0"`.
6. Add minimal routing/operational fields needed by Wazuh/index template.
7. Normalize only fields that create mapping risk: dates, IPs, ports, booleans, empty strings.
8. Prefer strings/keywords over numeric inference for vendor payload fields unless the field is operational and stable.

## Recommended parser skeleton

```vrl
# Save original
original_msg = string!(.message)
.event.original = original_msg
.parser_version = "wazuh-{source}-1.0"

# Parse source
parsed, err = parse_json(original_msg)
if err == null && is_string(parsed) {
    parsed, err = parse_json(string!(parsed))
}

if err == null {
    parsed_obj = object!(parsed)
    .{vendor_namespace} = parsed_obj
} else {
    .parse_error = to_string(err) ?? "parse_json failed"
}

# Keep vendor strings, booleans, nulls, arrays and nesting exactly. Mapping
# stability requires an evidenced per-path quarantine, not root-wide conversion.
```

## Array handling pattern

For JSON sources with arrays of objects, avoid numeric object indexes (`0`, `1`, `2`) in field paths.

Preferred pattern from `wazuh-microsoft-365`:

```text
Actor: [{ID:"a", Type:0}, {ID:"b", Type:5}]
```

becomes:

```json
"office365": {
  "Actor": {
    "ID": ["a", "b"],
    "Type": [0, 5]
  }
}
```

Benefits:

- filterable fields
- no dynamic path explosion
- no `array.0.field` mapping shape
- relationship order preserved by parallel arrays

Ceiling: this loses row-level object grouping for queries. Upgrade path: store raw array JSON string alongside extracted helper fields if row-level correlation is required.

## Operational fields

Use stable top-level fields for routing/search:

| Field | Type | Notes |
|---|---|---|
| `@timestamp` | date | if parser sets it; else omit |
| `timestamp` | date | Wazuh-compatible time field if needed |
| `source.ip` | ip | validate; fallback `0.0.0.0` only if downstream requires it |
| `destination.ip` | ip | validate; fallback `0.0.0.0` only if downstream requires it |
| `source.port` | integer | set only if stable; otherwise omit/fallback `0` only by contract |
| `destination.port` | integer | same |
| `observer_host` | keyword | Vector host/source host |
| `source_type` | keyword | parser/source label |
| `parser_version` | keyword | `wazuh-{source}-x.y` |
| `parse_error` | keyword | set on parse failure |
| `index_name` | keyword | optional routing field |
| `office_hours_status` | keyword | optional use-case helper |

## Index template contract

Wazuh-only index template differs from normal parser template:

```json
PUT _template/wazuh-{source}
{
  "order": 1,
  "index_patterns": ["wazuh-{source}-*"],
  "settings": {
    "index": {
      "number_of_shards": "1",
      "number_of_replicas": "0",
      "refresh_interval": "5s"
    }
  },
  "mappings": {
    "date_detection": false,
    "dynamic_templates": [
      {
        "strings_as_keyword": {
          "match_mapping_type": "string",
          "mapping": {
            "type": "keyword",
            "ignore_above": 8192
          }
        }
      }
    ],
    "properties": {
      "@timestamp": { "type": "date", "ignore_malformed": true },
      "timestamp": { "type": "date", "ignore_malformed": true },
      "source.ip": { "type": "ip", "ignore_malformed": true },
      "destination.ip": { "type": "ip", "ignore_malformed": true },
      "source.port": { "type": "integer", "ignore_malformed": true },
      "destination.port": { "type": "integer", "ignore_malformed": true },
      "parser_version": { "type": "keyword" },
      "parse_error": { "type": "keyword" },
      "index_name": { "type": "keyword" }
    }
  }
}
```

For Wazuh-wrapped documents, also map `data.*` equivalents if the output lands under `data`:

```json
"data.source.ip": { "type": "ip", "ignore_malformed": true },
"data.destination.ip": { "type": "ip", "ignore_malformed": true },
"data.source.port": { "type": "integer", "ignore_malformed": true },
"data.destination.port": { "type": "integer", "ignore_malformed": true },
"data.parser_version": { "type": "keyword" },
"data.parse_error": { "type": "keyword" }
```

## Template rules

1. Use legacy `PUT _template/...` if target Wazuh/OpenSearch expects legacy templates.
2. `index_patterns` must be `wazuh-{source}-*`.
3. Set `date_detection: false`; explicitly map stable date fields.
4. Strings should default to keyword via dynamic template.
5. Explicitly map only stable typed operational fields and known safe vendor dates/IPs.
6. Every explicit `date`, `ip`, `integer` should use `ignore_malformed: true`.
7. Avoid normal ECS-only fields unless parser actually produces them.
8. Do not include normal parser `failed-parse` pattern unless Wazuh flow explicitly writes it.

## AWS Wazuh rules grouping

When building Wazuh-only AWS parsers, match Wazuh's native rule grouping first. The default rules live in:

- `wazuh/ruleset/rules/0350-amazon_rules.xml` — legacy Wazuh AWS integration, rule IDs `80200-80499`.
- `wazuh/ruleset/rules/0990-amazon-security-lake_rules.xml` — Amazon Security Lake / OCSF, rule IDs `99000-99100`.
- `wazuh/ruleset/rules/0998-aws-security-hub-rules.xml` — AWS Security Hub findings, rule IDs `99800-99860`.

Legacy AWS integration starts at rule `80200` and requires:

```text
integration = aws
aws.source = cloudtrail | guardduty | macie | s3_server_access | vpc | waf | config | trustedadvisor | kms | inspector
```

Legacy AWS mapping:

| Source | Base rule | Required discriminator | Rule group |
|---|---:|---|---|
| All AWS integration | `80200` | `integration=aws` | `amazon,aws` |
| CloudTrail | `80202` | `aws.source=cloudtrail` | `aws_cloudtrail` |
| GuardDuty | `80300` | `aws.source=guardduty` | `aws_guardduty` |
| Macie | `80350` | `aws.source=macie` | `aws_macie` |
| S3 access logs | `80360` | `aws.source=s3_server_access` | `s3` |
| VPC Flow | `80400` | `aws.source=vpc` | `aws_vpcflow` |
| WAF | `80440` | `aws.source=waf` | `aws_waf` |
| Config | `80450` | `aws.source=config` | `aws_config` |
| Trusted Advisor | `80480` | `aws.source=trustedadvisor` | `aws_trusted_advisor` |
| KMS | `80490` | `aws.source=kms` | `aws_kms` |
| Inspector | `80495` | `aws.source=inspector` | `aws_inspector` |

Legacy AWS branch summary:

```text
80200 integration=aws
├─ 80202 aws.source=cloudtrail
│  ├─ 80203 errorCode exists
│  ├─ 80250 AccessDenied
│  ├─ 80251 DeleteObjects
│  ├─ 80252 high number deleted objects
│  ├─ 80253 ConsoleLogin success
│  ├─ 80254 ConsoleLogin failure
│  └─ 80255 high failed logins
├─ 80300 aws.source=guardduty
│  ├─ 80301 severity 0-3
│  ├─ 80302 severity 4-6
│  ├─ 80303 severity 7-9
│  └─ 80305-80307 PORT_PROBE detail
├─ 80350 aws.source=macie
│  ├─ 80351 LOW
│  ├─ 80352 MEDIUM
│  └─ 80353 HIGH
├─ 80360 aws.source=s3_server_access
│  ├─ 80361 DELETE
│  ├─ 80362 GET
│  ├─ 80363 REST.GET.OBJECT + 200 silent
│  ├─ 80364 PUT
│  ├─ 80365 PUT from S3 service silent
│  ├─ 80366 POST
│  ├─ 80367 error_code exists
│  ├─ 80368 access denied errors
│  ├─ 80369 multiple access denied
│  ├─ 80370 InvalidSecurity auth failure
│  └─ 80371 multiple auth failures
├─ 80400 aws.source=vpc → 80401 ACCEPT / 80402 REJECT
├─ 80440 aws.source=waf → 80441 ALLOW silent / 80442 BLOCK / 80443 repeated block
├─ 80450 aws.source=config → history/snapshot/compliance branches
├─ 80480 aws.source=trustedadvisor → ERROR/WARN/OK
├─ 80490 aws.source=kms → generic/user/internal branches
└─ 80495 aws.source=inspector → High/Medium/Low/Informational
```

AWS Security Hub is separate from normal CloudTrail/GuardDuty branch logic. It links from `80200`, then matches:

```text
aws.source = securityhub | aws.securityhub
aws.finding.Compliance.SecurityControlId = service control prefix
aws.finding.ProductName = product finding source
```

Security Hub mapping:

| Area | Base rules | Discriminator |
|---|---:|---|
| Root | `99800` | `aws.source=securityhub|aws.securityhub` |
| Service control groups | `99801-99832` | `aws.finding.Compliance.SecurityControlId` prefix |
| Product findings | `99833-99835` | `aws.finding.ProductName` |
| Critical controls | `99836-99858` | failed active specific controls |
| Other controls | `99859-99860` | EC2 public IPv4 / S3 public bucket |

Security Hub service control prefixes:

```text
99801 Account.*
99802 ACM.*
99803 APIGateway.*
99804 AppSync.*
99805 AutoScaling.*
99806 CloudFront.*
99807 CloudTrail.*
99808 CloudWatch.*
99809 CodeBuild.*
99810 DMS.*
99811 DocumentDB.*
99812 EC2.*
99813 ECR.*
99814 ECS.*
99815 EKS.*
99816 ElastiCache.*
99817 ElasticBeanstalk.*
99818 EMR.*
99819 ES.*
99820 GuardDuty.*
99821 IAM.*
99822 KMS.*
99823 Lambda.*
99824 Macie.*
99825 Neptune.*
99826 Opensearch.*
99827 RDS.*
99828 Redshift.*
99829 S3.*
99830 SageMaker.*
99831 SSM.*
99832 WAF.*
```

Amazon Security Lake uses OCSF-like fields, not legacy `aws.*` routing:

```text
activity_id exists
category_uid exists
metadata.product.name = CloudTrail | Amazon VPC | Route 53
```

Security Lake mapping:

| Source | Base rule | Required discriminator | Child range |
|---|---:|---|---|
| All Security Lake | `99000` | `activity_id` + `category_uid` | all |
| CloudTrail | `99001` | `metadata.product.name=CloudTrail` | `99020-99049` |
| Amazon VPC | `99002` | `metadata.product.name=Amazon VPC` | `99050-99079` |
| Route 53 | `99003` | `metadata.product.name=Route 53` | `99080-99099` |

Security Lake CloudTrail highlights:

```text
99001 metadata.product.name=CloudTrail
├─ 99020 failed API operation: api.response.error != null
├─ 99021 too many failed API ops same src_endpoint.ip
├─ 99022 success API op with user + src ip
├─ 99023 success API op no user/no src ip
├─ 99024 success API op src ip only
├─ 99025 success API op user only
├─ 99026 GetPasswordData
├─ 99027 multiple GetPasswordData
├─ 99028 AuthorizeSecurityGroupIngress
├─ 99029 CreateRole/UpdateAssumeRolePolicy + sts:AssumeRole
└─ 99030 PutEventSelectors disable management event logging
```

AWS parser decision table:

| Input type | Required Wazuh fields | Do not use |
|---|---|---|
| Wazuh AWS module / legacy AWS logs | `integration=aws`, correct `aws.source` | OCSF `metadata.product.name` as primary routing |
| CloudTrail legacy | `aws.source=cloudtrail`, `aws.eventName`, optional `aws.errorCode` | Security Hub `aws.finding.*` as primary routing |
| GuardDuty legacy | `aws.source=guardduty`, `aws.severity`, `aws.service.action.actionType` | CloudTrail `aws.eventName` as primary routing |
| Security Hub | `aws.source=securityhub` or `aws.source=aws.securityhub`, `aws.finding.*` | GuardDuty legacy severity-only routing |
| Security Lake | `activity_id`, `category_uid`, `metadata.product.name` | legacy `aws.source` as primary routing |

## Microsoft 365 / Office365 Wazuh rules grouping

Office365 and Microsoft Graph are separate Wazuh rule families. Do not mix namespaces.

Default rules live in:

- `wazuh/ruleset/rules/0755-office365_rules.xml` — Office 365, rule IDs `91531-91650`.
- `wazuh/ruleset/rules/0995-microsoft-graph_rules.xml` — Microsoft Graph, `ms-graph` group.

Office365 starts from JSON decoded events with `integration=office365`:

```text
integration = office365
office365.RecordType = <number>
office365.Workload = <workload>
office365.Operation = <operation>
```

Office365 base chain:

```text
91531 integration=office365
└─ 91532 office365.RecordType numeric
   ├─ RecordType-specific service groups
   └─ office365.Operation-specific detections
```

Office365 namespace rule: use `office365.*` for matching. Do not emit `office_365.*` as the primary Wazuh routing namespace; some rule descriptions contain `office_365.*` typos, but match fields use `office365.*`.

Common Office365 RecordType routing examples:

| RecordType | Service/group |
|---:|---|
| `1` | ExchangeAdmin |
| `2` | ExchangeItem |
| `4` | SharePoint |
| `6` | SharePointFileOperation |
| `7` | OneDrive |
| `8` | AzureActiveDirectory |
| `9` | AzureActiveDirectoryAccountLogon |
| `15` | AzureActiveDirectoryStsLogon |
| `20` | PowerBIAudit |
| `25` | MicrosoftTeams |
| `28` | ThreatIntelligence |
| `40` | SecurityComplianceAlerts |
| `57` | MicrosoftTeamsAdmin |
| `63` | DLPEndpoint |
| `64` | AirInvestigation |
| `65` | Quarantine |
| `67` | ApplicationAudit |

Office365 Operation rules still depend on base `91532`, so emit both `office365.RecordType` and `office365.Operation` when possible.

Microsoft Graph starts from `json-msgraph` decoded events with `integration=ms-graph`:

```text
integration = ms-graph
ms-graph.relationship = alerts | alerts_v2 | incidents | auditEvents | managedDevices | detectedApps | riskDetections | servicePrincipalRiskDetections
ms-graph.severity = unknown | informational | low | medium | high
ms-graph.category = General | CommandAndControl | Collection | CredentialAccess | DefenseEvasion | Discovery | Exfiltration | Exploit | Execution | InitialAccess | LateralMovement | Malware | Persistence | PrivilegeEscalation | Ransomware | SuspiciousActivity
ms-graph.status = <status>
ms-graph.classification = <classification>
ms-graph.determination = <determination>
ms-graph.resource = <resource>
```

Microsoft 365 parser decision table:

| Input type | Required Wazuh fields | Do not use |
|---|---|---|
| Office365 audit | `integration=office365`, `office365.RecordType`, `office365.Workload`, `office365.Operation` | `ms-graph.*` as primary routing |
| Microsoft Graph alerts/incidents | `integration=ms-graph`, `ms-graph.relationship`, optional severity/category/status/classification/determination | `office365.*` as primary routing |

## Script integration

Normal Vector parser generation must exclude Wazuh-only folders:

```bash
! -path "*/wazuh-*/*"
```

This keeps `create-vector-config.sh {source}` and `update-deployed-parsers.sh` from selecting Wazuh-only parsers.

If a Wazuh-only parser needs its own deploy flow later, make that explicit instead of piggybacking normal ECS/snake_case workflow.
