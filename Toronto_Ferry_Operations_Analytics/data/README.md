# Data provenance and grain

Source: [City of Toronto, Toronto Island Ferry Ticket Counts](https://open.toronto.ca/dataset/toronto-island-ferry-ticket-counts).
Contains information licensed under the [Open Government Licence – Toronto](https://open.toronto.ca/open-data-licence/).

This is the user-provided snapshot through 2025-12-21, split into annual gzip CSV files without changing the source values. No live feed is assumed. No personal information is present. The original CSV can also be passed via `--input`.

| Source field | Meaning |
|---|---|
| _id | Source row identifier; not a ticket or passenger ID |
| Timestamp | Source-reported 15-minute time bucket; interpreted as local wall-clock time, no timezone conversion |
| Sales Count | Tickets sold in the interval (all product types and channels combined) |
| Redemption Count | Tickets redeemed in the interval (proxy for outbound terminal demand, not actual boarded passenger counts) |

Missing buckets are unknown, **not zeros**. Recorded zeros are retained. Calendar days without any records are explicitly marked. A day with fewer than 24 observed buckets or at either snapshot boundary is flagged for sensitivity; this is a heuristic, not proof of missing operational data. No destination, vessel, capacity, fare, channel, passenger identifier or departure is available.
