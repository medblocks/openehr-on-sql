# Codes and value sets

A template says which codes an element may hold. How the contract checks them depends on where the codes are written down. Most templates list their codes themselves, and then there is nothing to do: the codes are in the contract. Only a template that binds a value set kept outside the template needs the codes loaded next to your data before the test.

Section 12 of the [specification](docs/modules/openehr_on_sql/pages/types.adoc#_12_data_types) is the full definition. This page is the practical side.

## Codes the template lists

**Local codes.** Most coded elements of an archetype have their own list of codes, such as the positions of a blood pressure measurement. The contract has one column for such an element, holding the text of the code in the template's language, and the list of texts as its valid values:

| column | holds |
|---|---|
| `position` | `Sitting`, one of `Standing`, `Sitting`, `Reclining`, `Lying`, `Lying with tilt to left` |

You write the text a person reads. The export finds the code (`at1001`) from the template. Ordinals work the same way, with the number and its symbol in two columns, such as `respiration_rate` = `2` and `respiration_rate_symbol` = `21-24` in NEWS2. The contract checks that the two go together.

**External codes the template lists.** A template can also name codes of an external terminology one by one, such as a handful of SNOMED CT codes. Then the element has three columns, the text, the code and the terminology:

| column | holds |
|---|---|
| `severity` | `Moderate` |
| `severity_code` | `6736007` |
| `severity_terminology` | `SNOMED-CT` |

A rule checks the code and the terminology as one pair, so a code of one terminology cannot pass with the name of another. When the template gives the text of a code, the text is checked too.

In both cases the codes are inside the contract. The test needs nothing else.

## Value sets the template binds

A template can bind an element to a FHIR value set, named by its canonical URL, without listing the codes. The value set may hold thousands of codes, and its content is maintained elsewhere, by a terminology server. The binding is written in the template like this:

```xml
<referenceSetUri>terminology://fhir.hl7.org/ValueSet/$expand?url=http://hl7.org/fhir/ValueSet/condition-severity</referenceSetUri>
```

This is the form in which openEHR templates already bind FHIR value sets, and which CDRs already read. A value set that SNOMED CT's expression constraint language (ECL) defines is bound by its FHIR implicit value set URL, with spaces written as `%20`:

```
terminology://fhir.hl7.org/ValueSet/$expand?url=http://snomed.info/sct?fhir_vs=ecl/<<%20404684003%20:%20363698007%20=%20<<%2039057004
```

A version is part of the canonical URL, in FHIR's form `<url>|<version>`. Any other form of binding is refused when the template is compiled, with the path of the node.

The element has the same three columns. `severity_terminology` holds the URI of the code system, as the value set gives it, such as `http://snomed.info/sct`. The contract names the value set on the code column, so a tool can find it:

```yaml
- name: severity_code
  logicalType: string
  authoritativeDefinitions:
  - type: valueSet
    url: http://hl7.org/fhir/ValueSet/condition-severity
```

### The table of value set members

The contract checks the codes against one table, `value_set_member`, which holds the codes of every value set, one row for each code:

| column | holds |
|---|---|
| `value_set` | the canonical URL of the value set, as the template gives it |
| `system` | the code system of the code |
| `code` | the code |
| `display` | the display of the code, for people to read |

These are the columns of the value set relation of SQL on FHIR's [Terminology in SQL](https://build.fhir.org/ig/HL7/sql-on-fhir/en/terminology-in-sql.html), with `value_set` added. One table serves every contract in the place that holds your data.

Each bound element has a rule that every code in its column is a member of its value set:

```sql
SELECT COUNT(*) FROM {object} AS r
WHERE r.severity_code IS NOT NULL
  AND NOT EXISTS (SELECT 1 FROM value_set_member AS m
                  WHERE m.value_set = 'http://hl7.org/fhir/ValueSet/condition-severity'
                    AND m.system = r.severity_terminology
                    AND m.code = r.severity_code)
```

The rules are plain SQL, so any tool that runs the contract checks the codes, on any engine.

### Getting the codes in

The compiler never reaches out to a terminology server, so the same template always compiles to the same contract. The codes are fetched in a separate step:

```sh
ehrsql compile diagnosis.opt -o diagnosis.yaml
ehrsql value-sets expand diagnosis.yaml --tx https://tx.fhir.org/r4 -o value_set_member.csv
ehrsql value-sets load value_set_member.csv --servers servers.yaml
ehrsql test diagnosis.yaml --servers servers.yaml
```

**Expand.** `ehrsql value-sets expand` expands every value set that one or more contracts bind, with the FHIR operation `ValueSet/$expand`, following the pages of the expansion until it has every code. It writes them to one CSV file:

```csv
value_set,system,code,display
http://hl7.org/fhir/ValueSet/condition-severity,http://snomed.info/sct,255604002,Mild
http://hl7.org/fhir/ValueSet/condition-severity,http://snomed.info/sct,6736007,Moderate
```

When a value set cannot be expanded, the command names it, writes no file, and exits with 1. A terminology server holds the value sets it was given: tx.fhir.org holds the HL7 ones, but not, for example, those of a national body such as the KBV. Use the server that holds yours.

**Pin.** The same command pins the number of codes of each value set in the contracts, in the rule `value_set_member_loaded`. The table is in your data, and anyone who can write to it could load half a value set, another version of it, or a code of their own, and the codes would then pass. With the pin, the rule fails when a value set is missing, loaded in part, or has codes added. Publish the contracts and the CSV file together: the contract says which codes it accepts, and the file holds them. Compiling again removes the pins, so expand again after each compile. In the tests of this repository, [`kds_diagnose.pinned.yaml`](tests/contracts/kds_diagnose.pinned.yaml) is a contract after `expand`, and [`kds_diagnose.yaml`](tests/contracts/kds_diagnose.yaml) is the same contract as compiled.

**Load.** `ehrsql value-sets load` writes the file into the table, through the same servers file as the test. It creates the table when it is missing. Each value set in the file replaces that value set's rows, and the other value sets stay, so the value sets of many contracts share the table. It works on any server type the Data Contract CLI supports; only DuckDB and PostgreSQL are tested here. The credentials must be allowed to create the table and to delete and insert rows. The delete and the insert are two steps: if the insert fails, those value sets are empty, and the test fails and says to load them.

The load creates no indexes, since there is no portable way to, and indexes are the choice of whoever runs the database. It prints the statement to run once:

```text
value_set_member: 18 codes of 6 value sets loaded
To make the checks fast, run once on postgres:
  CREATE INDEX IF NOT EXISTS value_set_member_lookup ON value_set_member (value_set, system, code);
```

On Snowflake and Databricks it suggests clustering on `value_set`, and on BigQuery a clustered copy of the table. On DuckDB it suggests nothing, as DuckDB needs no index for these checks.

The file can also be loaded with any other tool. For example, in DuckDB:

```sql
CREATE TABLE value_set_member (value_set VARCHAR NOT NULL, system VARCHAR NOT NULL,
  code VARCHAR NOT NULL, display VARCHAR);
COPY value_set_member FROM 'value_set_member.csv' (HEADER);
```

**Test.** When the codes are not loaded, the rules that read `value_set_member` fail like any other rule, and `ehrsql test` says that the codes may not be loaded. Nothing runs before the rules, so `datacontract test` gives the same result.

## What is not covered

- Value sets that are not FHIR value sets, and bindings in any form other than the one above.
- Subsumption: checking that a code falls under a concept, other than through an ECL value set that the terminology server expands.
- Concept maps between terminologies. Map codes in your own SQL before the contract's tables.
- A name of a node that the template codes in an external terminology is written as plain text.
