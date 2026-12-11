# External terminology with FHIR value sets (DuckDB)

This example uses the German **KDS Diagnose** template ([`kds_diagnose.opt`](kds_diagnose.opt)), which binds six external FHIR value sets using `referenceSetUri`:

- `http://hl7.org/fhir/ValueSet/condition-severity` (SNOMED CT)
- `http://terminology.hl7.org/ValueSet/condition-clinical` (HL7)
- `http://hl7.org/fhir/ValueSet/body-site` (SNOMED CT)
- `http://fhir.de/ValueSet/lebensphase-de` (SNOMED CT)
- `https://fhir.kbv.de/ValueSet/KBV_VS_SFHIR_ICD_SEITENLOKALISATION` (KBV)
- `https://fhir.kbv.de/ValueSet/KBV_VS_SFHIR_ICD_DIAGNOSESICHERHEIT` (KBV)

Because compilation is a pure function of the template, the compiler emits `value_set_member` in the contract along with SQL quality rules checking every bound code against it. See [TERMINOLOGY.md](../../TERMINOLOGY.md) for the full explanation.

## 1. Compile the contract

From this directory:

```sh
ehrsql compile kds_diagnose.opt -o kds_diagnose.yaml
```

## 2. Create the tables in DuckDB

```sh
datacontract export sql --dialect postgres kds_diagnose.yaml --output tables.sql
uvx --from 'duckdb-cli~=1.5.0' duckdb diagnose.duckdb < tables.sql
```

## 3. Load the FHIR value sets into `value_set_member`

Against a live FHIR terminology server (such as Ontoserver or `tx.fhir.org`), expand all six value sets directly from the contract and pin their code counts:

```sh
ehrsql value-sets expand kds_diagnose.yaml --tx https://r4.ontoserver.csiro.au/fhir -o value_set_member.csv
```

To run offline right away, this folder includes a sample [`value_set_member.csv`](value_set_member.csv) with real codes for all six value sets. Load it into DuckDB:

```sh
ehrsql value-sets load value_set_member.csv --servers servers.yaml
```

## 4. Load sample clinical data and validate

```sh
uvx --from 'duckdb-cli~=1.5.0' duckdb diagnose.duckdb < data.sql
ehrsql test kds_diagnose.yaml --servers servers.yaml
```

Every schema check, key check, and external value set membership check runs in SQL inside DuckDB and passes.

## 5. See an invalid code fail validation

Insert a code that is not in `condition-severity` (or has the wrong code system) and re-run `ehrsql test`:

```sh
uvx --from 'duckdb-cli~=1.5.0' duckdb diagnose.duckdb \
  "UPDATE diagnose SET schweregrad_code = '999999' WHERE id = 'diag-1';"
ehrsql test kds_diagnose.yaml --servers servers.yaml
```

The `schweregrad_value_set` rule fails and reports 1 violating row.
