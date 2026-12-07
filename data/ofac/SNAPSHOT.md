# OFAC SDN list snapshot

Downloaded 2026-12-07 from the U.S. Treasury Sanctions List Service:

| File | Source | SHA-256 of the uncompressed file |
|---|---|---|
| `SDN.CSV.gz` | https://sanctionslistservice.ofac.treas.gov/api/PublicationPreview/exports/SDN.CSV | `f97466c0c602c0924a403d139887fd76aa636c352ad9863f45e5823e47ad8a08` |
| `ALT.CSV.gz` | https://sanctionslistservice.ofac.treas.gov/api/PublicationPreview/exports/ALT.CSV | `006a629ea4195a80e11a883745129fba643a85f9994a37da1ca09092cbeb9cee` |

19 630 entries (7 574 individuals, 10 144 organisations, 1 570 vessels, 342
aircraft) and 20 258 aliases: 39 888 searchable names.

The snapshot is committed so that the benchmark is reproducible: the list
changes almost daily, and queries refer to SDN entry numbers. Data published
by OFAC is a U.S. government work and is in the public domain.

To screen against the current list, download fresh files and pass them in:

```bash
sanctions-screen screen "Name" --sdn SDN.CSV --alt ALT.CSV
```
