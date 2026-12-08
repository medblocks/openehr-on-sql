# openEHR on SQL

Status: working draft 0.1.

## 1. Preface

### 1.1 Purpose

openEHR on SQL expresses openEHR clinical models as **data contracts**: sets of tables with typed columns, keys, value sets and rules that any SQL engine can hold and any data team can implement. A **contract template** constrains one or more archetypes into a contract. Data that conforms to the contract can be exported, without loss of anything the contract holds, as valid canonical COMPOSITIONs into any openEHR CDR.

openEHR's clinical models are hard to use where most clinical data now lives: in existing clinical systems and in data lakes (section 2). This specification has three parts (section 4):

1. **Computable definitions.** A contract template compiles, deterministically, into a contract that both machines and people can read, written in the open standard for data contracts (the Open Data Contract Standard, ODCS)
2. **Validation.** Rules, tools and recommendations that check data held in any supported target against its contract, so a producer (section 3.2) can show that its data conforms. This serves the same goal as ODCS.
3. **Export.** A pipeline that turns conforming data into canonical COMPOSITIONs and commits them to an openEHR CDR that holds the same operational template.

To make the contracts implementable by people who are not openEHR specialists, the specification deliberately simplifies the Reference Model. It keeps everything the clinical modeller specified, and replaces the generic structures that carry it with ordinary tables and columns (section 3).

The contracts may be used inside a clinical application, at the edge of one, or in a data lake that brings many sources together. The specification does not favour one of these, and section 3.2 describes each.

### 1.2 Audience

- The openEHR community: clinical modellers, CDR vendors and specification editors.
- Vendors of clinical systems that do not run on openEHR, but whose data should be available in openEHR form.
- Data engineers and analysts who build health data platforms on SQL engines and data lakes.

### 1.3 Related documents

openEHR specifications:

- Architecture Overview (BASE), especially §3 (aims), §4.1 (multi-level modelling), §10 (archetypes and templates) and §14 (integrating openEHR with other systems).
- EHR Information Model, Common Information Model (especially §3.1.3, Feeder System Audit), Data Types and Data Structures Information Models (RM).
- EHR Extract Information Model (RM), especially §2.2.2 (non-openEHR environments), §2.3.6 (provision of data from non-openEHR systems) and §6 (Generic Extract).
- Integration Information Model (RM), for `GENERIC_ENTRY` and integration archetypes.
- Operational Template (ADL 1.4) and the openEHR Archetype Profile.
- REST API (ITS-REST), EHR and Definition endpoints, used by the export.
- Simplified Data Template and Simplified Formats (ITS-REST), which are a related simplification for JSON.

Other standards and practice:

- Open Data Contract Standard (ODCS) v3.
- The medallion (bronze, silver, gold) pattern for data lakes.
- HL7 FHIR Bulk Data Access and the OHDSI OMOP Common Data Model, as examples of export and tabular formats that other health standards provide.
- SQL on FHIR v2 (HL7), whose ViewDefinitions turn FHIR resources into portable tabular views.

### 1.4 Nomenclature

The following terms are used in this document with the meanings given here.

- **Archetype**: a maximal, clinician-authored model of one clinical concept.
- **Template**: an operational template (ADL 1.4) that constrains one or more archetypes. In common openEHR practice, one template corresponds to one form or document.
- **Contract**: the set of tables that one template compiles to, with their columns, keys, rules and lineage. Sections 9 to 14 define it.
- **Contract template**: the maximal template for one use case, from which a contract is compiled. It covers everything the use case needs to represent, so every narrower template for the same use case fits within it (section 5).
- **Producer**: the party that publishes data conforming to a contract and is accountable for its conformance, in the sense of ODCS. In openEHR terms, it operates an originating or intermediate system of the feeder chain (Common IM §3.1.3). A role, not a kind of organisation (section 3.2).
- **Consumer**: a party that reads conforming data and relies on the contract, including the exporter and the CDR it commits to.
- **Vendor**: a supplier of a clinical system or a CDR. A vendor is a producer only when it publishes conforming data.
- **CDR**: an openEHR Clinical Data Repository that implements the REST API.
- **Engine**: the database or data lake engine that holds the tables, such as PostgreSQL, DuckDB, Databricks, Snowflake or BigQuery.
- **Lineage**: the annotation on each table and column that says which template node, and which part of which RM value, it holds (section 8.1).
- **Data lake**: any analytical data platform in which an organisation brings together data copied from many sources, to transform and query it. This includes a data warehouse (structured tables, optimised for queries), a data lake in the narrow sense (raw files in cheap object storage) and a lakehouse (both: open table formats such as Apache Iceberg on object storage, queried with SQL). Examples are Databricks, Snowflake, BigQuery and Microsoft Fabric. This document uses "data lake" for all three. A data lake is analytical. It is not the system in which clinical work is recorded.

### 1.5 Status

This is a working draft. Points in this document and in the specification that are not yet settled are marked **TBD**.

### 1.6 Feedback

TBD: where feedback should go (openEHR Discourse ITS category, GitHub issues on the repository).

### 1.7 Conformance

Conformance is defined on **data**, not on systems: a set of tables conforms to a contract when every table and column exists with the right type and every rule of the contract holds on every row ([section 15.1](#151-conformance-of-the-data)). Section 4.2 describes how this is checked. An exporter conforms when every conforming row set it reads becomes a composition that the CDR accepts against the same template (section 4.3).

Defining conformance on data, not on systems, lets the same contract apply in each of the three contexts in section 3.2.

In the normative sections, the key words MUST, MUST NOT, SHOULD and MAY are used as in RFC 2119.

## 2. Background

### 2.1 What openEHR set out to do

openEHR was designed to build a better electronic health record. The Architecture Overview describes the aim as a patient-centric, lifelong, shared-care record (§3.2). The systems it lists are mostly records: shared-care and regional EHRs, national summary EHRs, GP systems and hospital EMRs (§3.3). The CDR, runtime templates and the REST API serve that aim: applications built on one platform, reading and writing one record, through standard interfaces.

### 2.2 What lasts: the clinical models

The lasting contribution of openEHR is multi-level modelling and the models it has produced. Clinicians author archetypes that describe clinical concepts maximally. These are reviewed in the open and kept separate from any software. The Architecture Overview states what this separation is for:

> archetypes now constitute a technology-independent, single-source expression of domain semantics, used to drive database schemas, software logic, GUI screen definitions, message schemas and all other technical expressions of the semantics. (§4.1.2)

A table definition and a data contract are two more of those technical expressions. This specification is one way to produce them.

### 2.3 New builds and existing systems

The Architecture Overview separates two situations. In a new build, where data is created through the openEHR APIs, "there is no issue". In "almost all other situations, existing data sources and sinks have to be accounted for", and "most hospital and GP products have their own private models of data and terminology usage" (§14.1).

Most organisations that adopt openEHR are in the second situation:

- They already run clinical systems in production, usually on transactional SQL databases.
- The data those systems capture is shaped by their workflows. A vendor cannot easily expose open, template-compatible compositions without rebuilding the workflows that produce the data.
- The openEHR REST API is a platform interface. Supporting it in practice means becoming a CDR, or keeping a CDR in sync. There is no smaller conformance point.
- Moving the source of truth from an existing system to a new CDR is a large and risky step, so many organisations do not take it.

> **[Diagram 1: new build versus existing systems.]** Left: applications on one openEHR CDR through the REST API. Right: several existing systems, each with its own database and model, and the open question of how their data reaches openEHR form.

### 2.4 What openEHR already planned for

openEHR addressed this from the start:

- **Integration archetypes** (Architecture Overview §14.2–14.3, Integration IM). The data conversion architecture has two steps. First, source data becomes `GENERIC_ENTRY` structures that mirror the source. Then mappings transform those into designed archetypes.
- **The EHR Extract** (EHR Extract IM). It covers non-openEHR environments (§2.2.2) and expects that developers of such systems "may decide to provide an openEHR-compatible export gateway" (§2.3.6). The Generic Extract (§6) is designed for systems that "do not natively contain standardised data of any kind".

So both uses this specification serves, integrating copied data and exporting from a vendor's own system, were already within openEHR's scope. What has been missing is a form of integration and export that a vendor or a data team can produce with the tools they already use. Neither mechanism has filled that role in practice.

Integration archetypes:

- Both steps happen inside an openEHR system. Source data must first be committed as compositions, and each transformation produces new compositions. openEHR has no concept of a view or a derived dataset, so every intermediate layer is a stored copy. A layered pipeline such as the medallion pattern (section 2.5) cannot be expressed in openEHR as it stands.
- The specifications do not define how the mappings between integration and designed archetypes are written; the Architecture Overview leaves them to "archetype authors using tools" (§14.3). There is no standard to version, test or share them with.
- openEHR systems are transactional by design. They are optimised for reading and writing one patient's record, not for the bulk, set-based transformations of ELT.
- Few production systems known to the authors use integration archetypes.

The EHR Extract:

- It carries the full Reference Model, the versioned-object serialisation and a message envelope. Producing one requires most of what a CDR already does.
- Some of its use cases, such as multiple-patient batch send (§2.3.2), still have open "To Be Determined" points.
- The REST API defines no Extract endpoint, and the platform conformance specification has no tests for it.
- The specification has not changed since its last amendment in May 2016.
- No vendor known to the authors has implemented it in production.

### 2.5 How data platforms have changed

Since the core openEHR specifications were written, the place where an organisation's data comes together has moved:

- **SQL is the common language.** Most clinical applications store data in relational databases, and there are many more SQL engineers than openEHR engineers.
- **The data lake is the centre of gravity.** Organisations copy data from many sources into a data lake (Databricks, Snowflake, BigQuery, Fabric, or open formats such as Apache Iceberg). Storage and compute are separated, and the engines are columnar.
- **ELT has replaced ETL.** Raw data is loaded first, then transformed inside the platform with versioned, tested SQL (dbt, SQLMesh), with lineage and documentation. The transformations are usually arranged in layers. The most common arrangement is the medallion pattern: raw copies of source data (bronze) are refined into cleaned, conformed models (silver), and then into tables shaped for a use case (gold).
- **Data contracts are how teams agree on data.** A producer publishes the shape, types, rules and meaning of a dataset, and a consumer tests against it. ODCS standardises this.

Other health standards meet data teams there. FHIR provides Bulk Data export as files with one resource per line, and SQL on FHIR defines portable views that turn FHIR resources into tables for analytics. OMOP is a set of table definitions. FHIR and OMOP were widely adopted partly because a producer can generate them without rebuilding its system. A FHIR producer can implement only the resources and profiles that matter to it, and still take part.

openEHR has more complete clinical models than either, but no such entry point. There is no way to ask a producer for one clinical concept, or a specific set of fields, without asking it to adopt the openEHR platform as a whole: the Reference Model, compositions, templates at runtime and the REST API. That is an all-or-nothing request, and most producers decline it. The result is that data producers stay outside openEHR, and the value its models could unlock today, from data that already exists, stays locked.

## 3. Design principles

### 3.1 Meet data teams where they are at

A producer should be able to conform to one openEHR model without implementing the openEHR platform. The contract is that unit of agreement. It is much smaller than conformance to the REST API, and data that meets it is still openEHR in meaning and can still be exported to a CDR.

For this to work, the contract has to be written where data teams already work: in tables and SQL, and in ODCS, the open standard their tools read for data contracts. Section 4.1 describes the definitions that do this.

SQL, and the data lakes built on it, fit because it answers each of the problems in section 2:

| problem | how SQL answers it |
|---|---|
| Vendors cannot expose open, template-compatible compositions without rebuilding their workflows, and the REST API offers no smaller conformance point (2.3). | Most clinical systems already store data in relational databases. A vendor can publish views or exports over its own tables that conform to one contract, without changing its workflows or adopting a new platform. |
| There is no way to request one concept or a specific set of fields from a producer without asking it to adopt the whole platform (2.5). | A contract covers exactly what one template asks for. A producer can conform to one contract, or a few, and join incrementally, adding contracts as the need grows. |
| The EHR Extract requires most of what a CDR does, and has no endpoint or conformance tests (2.4). | Tables and files are the lightest export there is. Any engine can produce them, and the contract's rules test them where they are. |
| openEHR has no views, so every layer of an integration pipeline is a stored copy (2.4). | SQL has views and materialisations. Each layer is derived from the one before it, and a layered pipeline such as the medallion pattern is ordinary practice. |
| The mappings between integration and designed archetypes have no standard form (2.4). | Mappings are SQL transforms: versioned, reviewed, tested and documented like other code, with lineage from source to contract. |
| CDRs are transactional, built for one patient's record at a time, not for bulk transformation (2.4). | Data lakes separate storage from compute and charge for compute only when a query runs. Columnar engines transform and query a whole population at once, far more cheaply than running the same work through a CDR. |
| openEHR expertise is scarce (2.5). | SQL is the most widely known data language. A contract in tables can be implemented by any data engineer, and read by data catalogues and data quality tools through ODCS. |

### 3.2 Contexts of use, producers and consumers

The contract defines what conforming data is, not where it lives or who writes it. It can therefore be used in three contexts. Each context adds its own concerns, but the contract, validation and export are the same in all three.

```mermaid
flowchart LR
  K{{"Contract<br/>compiled from one OPT"}}

  subgraph C1["1 · Inside an application"]
    direction TB
    A1["Clinical application<br/><i>producer · originating system</i>"]
    T1[("Contract tables<br/>in the application's database")]
    A1 -->|reads and writes| T1
  end

  subgraph C2["2 · At the edge of an application"]
    direction TB
    A2["Clinical application<br/>own schema and workflows"]
    D2[("Application database")]
    T2[("Contract views<br/>or exported files")]
    A2 --> D2
    D2 -->|"views or scheduled export<br/><i>vendor: producer · originating system</i>"| T2
  end

  subgraph C3["3 · In a data lake"]
    direction TB
    S3["Source systems<br/><i>originating systems</i>"]
    B3[("Bronze<br/>raw copies")]
    T3[("Silver<br/>contract tables")]
    G3[("Gold<br/>use-case tables")]
    S3 --> B3
    B3 -->|"SQL transforms<br/><i>data team: producer · intermediate system</i>"| T3
    T3 --> G3
  end

  K -.->|defines| T1
  K -.->|defines| T2
  K -.->|defines| T3

  V["Validation<br/>same rules in every context"]
  T1 --> V
  T2 --> V
  T3 --> V

  V --> X["Exporter"]
  X -->|"REST API<br/><i>producer's system becomes the feeder system</i>"| CDR[("openEHR CDR<br/>holding the same OPT")]
```

*Figure 1. The three contexts of use, with the producer and its place in the openEHR feeder chain in each.*

**Inside a clinical application.** The application uses contract tables as its own storage and writes to them in its own transactions. It gets openEHR-modelled data without running a CDR. Transactions, access control, key generation and record versioning stay with the application.

**At the edge of a clinical application.** An existing application keeps its own database and workflows, and publishes conforming views or scheduled exports. This is the "openEHR-compatible export gateway" that the EHR Extract IM anticipates (§2.3.6), built with ordinary SQL. The vendor conforms only to the contracts that matter for its product.

**In a data lake.** Data from many source systems is copied into a data lake and transformed with SQL into contract tables. This is the two-step conversion of the Architecture Overview (§14.3) in a modern form. Bronze holds raw source copies, the role of integration archetypes. Silver holds the contract tables, the designed archetypes constrained by templates. Gold holds use-case tables derived from silver. Record linkage, terminology mapping and source lineage stay with the data lake.

| | inside an application | at the edge | in a data lake |
|---|---|---|---|
| producer | the application | the vendor | the data team that runs the transforms |
| place in the feeder chain (Common IM §3.1.3) | originating system | originating system | intermediate system |
| source of truth | the contract tables | the application's database | the source systems |
| how validation runs | database constraints and tests | the vendor before publishing, the buyer on receipt | on every build |

Producer and consumer have their ODCS meaning. The producer publishes conforming data and is accountable for it. A consumer reads that data and relies on the contract. These are roles, not kinds of organisation: a vendor is a producer only when it publishes conforming data, and a data lake consumes from its sources while producing for its own users.

On export, the CDR is the consumer and the producer's system becomes its feeder system, the relationship that FEEDER_AUDIT records. The export does not fill FEEDER_AUDIT yet ([Appendix A](#appendix-a-every-class-and-attribute)).

### 3.3 Reflecting the modeller's intent

The Reference Model is generic by design. It holds only the invariant concepts of a care record, so that one repository can store content defined by any archetype or template without a schema change (Architecture Overview §3.1, §4.1). The cost of that generality is a layer of generic containers (HISTORY, EVENT, ITEM_TREE, CLUSTER, ELEMENT), node identifiers and paths around every value.

A CDR needs that generality because it accepts models it has never seen. A data contract does not: its model is fixed before any data exists. In a contract, the generic structure stops being flexibility and becomes something every producer and consumer must navigate. Systolic blood pressure, at the template path

```
/content[openEHR-EHR-OBSERVATION.blood_pressure.v2]/data[at0001]/events[at0006]/data[at0003]/items[at0004]/value/magnitude
```

is, in a contract, the column `systolic` in the table `blood_pressure`.

This specification therefore separates **the clinical modeller's intent** from **the structures that carry it**:

- **Kept:** elements, data types, units, cardinalities, required elements, value sets and terminology bindings, term texts, and the identity of each archetype. These are what clinicians defined and reviewed.
- **Projected:** generic containers become rows and columns, paths become lineage annotations, and node identifiers become readable names.
- **Defaulted or left out:** Reference Model attributes that the contract does not hold. Each one is either derived from the template, set from configuration, or absent. The specification lists each one with its treatment and the value it takes ([section 9.6](#96-treatments) and [Appendix A](#appendix-a-every-class-and-attribute)).

Every conforming row set must export as a valid canonical COMPOSITION. Nothing the contract holds is lost, and everything it does not hold has a stated rule. That is what makes the simplification a projection of openEHR rather than a departure from it.

The export works in one direction only. A composition that uses Reference Model attributes the contract leaves out cannot be held in the contract's tables without losing those attributes. This specification accepts that trade-off on purpose. A contract that is simple enough to implement directly is worth more than one that can hold every composition the full Reference Model allows. The attributes left out are listed in [Appendix A](#appendix-a-every-class-and-attribute), and a later version can add any that prove necessary in practice.

The second test is that the tables work with the usual tools, without special effort or tribal knowledge. They fit the mental model of a regular developer: one row is one thing, a column holds one value under a readable name, keys are ordinary keys, and types are the engine's own. A SQL client, a BI tool or an ODCS validator can use the tables as they are, and a data engineer who has never read the Reference Model can write a transform into them. The openEHR knowledge that the export still needs, such as the template path of each column, sits in lineage annotations that the compiler writes. No producer has to write them by hand.

Decisions throughout this specification follow these principles. Each time it keeps, projects, defaults or leaves out a Reference Model attribute, it says which, and why.

> **[Diagram 2: intent versus carriers.]** One blood pressure OBSERVATION shown twice. Left: the RM tree with its containers and paths. Right: one table row. Arrows connect each element to its column, with the containers greyed out as "projected".

The specification changes neither the Reference Model nor the Archetype Model. Its only input is an operational template. Its output can always be exported to a CDR through the standard REST API, and the CDR validates every composition against the same template. A CDR stays a natural home for the record, and this specification extends where openEHR's models can be used.

## 4. Parts of the specification

The specification has three parts: computable definitions, validation, and export. They form one chain from the template to the CDR. The template is the single source of truth at every step.

> **[Diagram 3: the chain.]** OPT → compiler → contract (ODCS) → data in a target (application database, edge views, data lake tables) → validation (pass or fail per rule) → exporter → openEHR CDR holding the same OPT, which validates each composition again.

### 4.1 Computable definitions

The compiler turns one operational template into one contract. Compilation is a pure function of the template: the same template always gives the same files, with no hand edits and no other input.

The contract states, for every table and column:

- the shape: tables, columns, keys and the links between tables;
- the logical type of each column, and its physical type for the engine the contract is written for (PostgreSQL, DuckDB, Databricks, Snowflake or BigQuery);
- the rules: required columns, allowed values and value sets, minimum and maximum, unique and foreign keys, and checks;
- the meaning: the term text of each node, and the codes and value sets the template binds;
- the lineage: the template path and the part of the RM value that each table and column stands for.

The contract is written as one ODCS data contract, which carries it as agreed between producer and consumer: tables, columns, types, keys and quality rules. Data catalogues and data quality tools read it. The openEHR lineage travels in ODCS custom properties.

The specification does not tie the contract to any one transformation or testing tool. ODCS is vendor-neutral.

### 4.2 Validation

A producer must be able to show that its data conforms, wherever that data lives. Validation is how it does so. Its goal is the same as that of ODCS: a contract is only useful if data can be tested against it automatically.

A **target** is a place that holds data claiming to conform to a contract: tables in an application database, views at the edge of an application, tables in a data lake, or files. Validation checks a target against the contract at two levels:

1. **Structure**: every table and column of the contract exists, with the physical type of its engine.
2. **Rows**: every rule holds on every row: required columns, allowed values, ranges, keys, foreign keys and checks.

Each producer chooses how and when to validate, to suit its context (section 3.2). An application can enforce the rules as database constraints. A vendor can run them before it publishes its data. A data lake can run them on every build. Whatever the method, the target must also pass validation by an ODCS tool run against the contract. That gives producers and consumers one shared test of conformance.

### 4.3 Export

The exporter moves conforming data into an openEHR CDR. It reads the conforming tables and the same operational template the contract was compiled from. The target CDR must hold that template.

For each composition row, the exporter:

1. finds or creates the EHR of the subject
2. builds one canonical COMPOSITION
3. commits it through the REST API
4. records the row and the composition it became, so a later run does not commit it twice.

The normative part of the export is how rows become a composition ([section 16](#16-conversion-to-openehr)). The transport is the standard REST API, so any conforming CDR can be a target. The CDR validates every composition against the template, which closes the loop: the same template defines the contract, checks the data, and checks the composition.

The export bridges the openEHR on SQL specification to the openEHR REST API. Data held in contract tables, in any of the three contexts, can join a shared openEHR record when it needs to.

> **[Diagram 4: export.]** Conforming tables and the OPT → exporter (find or create EHR, build composition, commit, record in ledger) → CDR with the same OPT registered.

## 5. Contract templates

Operational Templates (OPTs) in this specification are not used the way openEHR usually uses them.

In common openEHR practice, templates are local and numerous: they "usually correspond closely to screen forms, printed reports, and in general, complete application-level lumps of information to be captured or sent" (Architecture Overview §10.1). A CDR typically holds many of them, each describing one slice of the record as one form captures it.

A **contract template** is the opposite: the maximal template for one use case. It covers everything the use case needs to represent, across all the forms, applications and sources that contribute to it. It is the union of those slices, not another slice. Data captured with any narrower template for the same use case must fit within it, so that a CDR's form templates and a producer's source data can all be represented in the one contract.

The contract template still constrains. A maximal archetype is too open to compile into columns: a choice of data types, an unfilled slot, an element that may repeat without limit, or an unbound value set has no single column form. The contract template closes those choices. It binds value sets, sets which elements are required, narrows cardinality (which decides whether a node is a column or its own table), names the archetypes that fill slots, and picks one data type where the archetype allows several. It leaves out only what no part of the use case needs.

There is one contract template per use case, published and reviewed like an archetype. It is not written per application or per form. It is an ordinary operational template, so modellers keep their existing tools and review process (Archetype Designer, CKM). It is also the template the target CDR must hold, so exported compositions conform to the contract template, not to any one form template in the CDR (section 4.3).

> **[Diagram 5: contract template.]** CKM archetypes (maximal) → one contract template per use case (the union of what its forms and sources need, with choices closed) → compiled contract. Beside it, several narrower form templates in a CDR, each shown as a subset of the contract template. Show the clinical review step at the contract template.

## 6. Relationship to other specifications

| specification | relationship |
|---|---|
| Reference Model, Archetype Model | Unchanged. The contract is derived from them; the export produces valid RM instances. |
| Operational Template (ADL 1.4) | The only input to the compiler, and the template the target CDR must hold. |
| REST API | Used by the export to register the template, create EHRs and commit compositions. |
| AQL | Not replaced. Contract tables are queried with SQL; a CDR that receives the export can still be queried with AQL. |
| EHR Extract | Same purpose at the vendor edge (section 3.2), with a lighter form. The contract could in future also serialise to an Extract. |
| Integration IM | The data lake context (section 3.2) is a SQL form of the two-step integration architecture. |
| Simplified Formats | A related simplification of the RM for JSON. The contract applies the same idea to tables. TBD: align names and conventions where possible. |
| SQL views over a CDR | Complementary. Views expose a CDR's data as tables; this specification starts from tables and ends in a CDR. |
| FHIR, OMOP | Not replaced. Both can be sources mapped into contract tables in a data lake. |
| SQL on FHIR | A different purpose. A ViewDefinition says how data already stored as FHIR resources is flattened into tables, usually for analytics. This specification starts from the clinical models: it turns what the modeller specified in archetypes and templates into a data contract that producers conform to, wherever their data comes from. A SQL on FHIR view over a FHIR store is one way a producer could write tables that conform to a contract. |
| ODCS | The format of the contract, as agreed between producer and consumer, with its quality rules; the recommended means of validation. |
| dbt, SQLMesh and similar tools | Not required. Reachable through the converters and tooling of ODCS, or by running the contract's rules as SQL. |

## 7. Scope

In scope:

- Compiling a template into a contract: tables, columns, logical and physical types, keys, rules, value sets and lineage.
- Writing the contract as an ODCS data contract.
- The definition of conforming data, validation of a target against a contract.
- Export of conforming data to an openEHR CDR that holds the same template.

Out of scope:

- How an application stores, versions or secures contract tables in its own transactions (section 3.2).
- How a data lake is layered, and how source data is mapped (section 3.2).
- Querying with AQL, and translating AQL to SQL.
- Demographics beyond the subject identifier.
- Validation against an external terminology, such as checking that a SNOMED CT code exists or falls within an intensional value set. Contracts check only the codes that the template lists. A later version will cover this.

## 8. Interface

An implementation of openEHR on SQL provides three operations. Each one is defined by its inputs and its outputs. The names are illustrative; an implementation can expose the operations as a command line, a library or a service.

### 8.1 Compile

| | |
|---|---|
| input | one operational template (ADL 1.4) |
| output | one data contract, in the Open Data Contract Standard (ODCS) version 3.2.0, as YAML |

Compilation MUST be a pure function of the template: the same template gives the same contract. It MUST NOT need any other input, such as archetype files, access to CKM, or a mapping file.

The contract has the `ehr` table (section 13), the `composition` table (section 14), and the tables of the template's content. Every table and column carries its lineage in an ODCS custom property named `openehr`: the Reference Model type it holds, and its path.

### 8.2 Test

| | |
|---|---|
| input | a contract, and a connection to the data that claims to conform to it |
| output | a result for each rule of the contract, passed or failed, with the number of rows that fail; and one overall result |

The data conforms when every rule passes (section 15). This is the interface of `datacontract test` in the Data Contract CLI: the connection is a server of the contract's ODCS `servers` section, or is given with the call. An implementation MAY use that tool, or any tool that runs the rules of an ODCS contract.

### 8.3 Export

| | |
|---|---|
| input | a contract, the template it was compiled from, a connection to conforming data, and a connection to a CDR through the openEHR REST API |
| output | for each composition row: committed, with the uid that the CDR gave the composition; skipped, because it was committed before; or failed, with the CDR's response |

An export SHOULD run only on data that passes the test. Section 16 says how the export builds and commits each composition.

## 9. Mapping the Reference Model to tables

Sections 9 to 12 say how the Reference Model becomes tables and columns. This section gives the rules for objects: when an object becomes columns of its parent's row, when it becomes a table of its own, and how tables and columns are named. Sections 10 to 12 give the columns of each type: the foundation types, the identifiers and the data types. Sections 13 and 14 apply all of this to EHR and COMPOSITION.

Appendix A lists every class and attribute of the Reference Model with its treatment. It is generated from the computable definitions that openEHR publishes, the BMM files of RM 1.1.0 and BASE 1.2.0.

Types are given as the ODCS `logicalType` and its `logicalTypeOptions`. Physical types for each engine are not covered yet.

#### The example used in this section

The examples in this section all come from one small template, "Weight check". It has one observation, Body weight, simplified from the CKM archetype `openEHR-EHR-OBSERVATION.body_weight.v2`. The node ids and codes in the examples are illustrative.

```
COMPOSITION  "Weight check"
└─ content
   └─ OBSERVATION  "Body weight"
      ├─ events             "Any event", "Birth"          two point events
      ├─ data               "Weight"                      DV_QUANTITY, 1..1, units kg or g
      │                     "Comment"                     DV_TEXT, 0..1
      ├─ state              "State of dress"              DV_CODED_TEXT, 0..1, three local codes
      │                     "Confounding factors"         DV_TEXT, 0..*
      └─ protocol           slot "Device"                 0..1, filled by CLUSTER "Device"
                               └─ "Device name"           DV_TEXT, 0..1
                                  "Manufacturer"          DV_TEXT, 0..1
```

The template compiles to five tables. Each table is shown below its parent, with the foreign key that points to the parent:

```
ehr
└─ composition                          ehr_id → ehr
   └─ body_weight                       composition_id → composition
      ├─ body_weight_confounding_factors    body_weight_id → body_weight
      └─ body_weight_device                 body_weight_id → body_weight
```

`ehr` and `composition` are the same in every contract (sections 13 and 14). The other three come from the template. The rest of this section explains why the template gives these three tables and these columns.

### 9.1 Rows

One row of a table holds one object, together with every object inside it that does not repeat.

The object of a row is one of these:

- an EHR, in the `ehr` table;
- a COMPOSITION, in the `composition` table;
- an entry, such as an OBSERVATION. For an observation, a row holds one event of it (section 9.9);
- a cluster that fills a slot (section 9.8);
- one item of an attribute that repeats (section 9.3).

In the example, one row of `body_weight` is one weighing: one event of the observation, with its weight, comment and state of dress.

### 9.2 An object that does not repeat merges into its parent

When an attribute holds at most one object (its cardinality is `0..1` or `1..1`), that object has no table of its own. Its attributes become columns of the parent's row. The rule applies again to the objects inside it, until every value is a column.

The name of a column is the path from the row to the value, with the names joined by `_`. For an element of the template, the name in the path is the element's name (section 9.7). For an attribute of the Reference Model, it is the attribute's name.

Two kinds of attribute add nothing to the name:

1. An attribute named `value`. Data values, identifiers and URIs keep their main value in `value`, so the column of a DV_TEXT is named after the element alone.
2. An attribute whose treatment is **flattened, no prefix**. Its object merges into the parent, but its name is not added. Appendix A marks each one. Examples are `COMPOSITION.context`, `EHR.ehr_status` and `DV_CODED_TEXT.defining_code`.

In the example, the element "Weight" holds a DV_QUANTITY. A quantity has a `magnitude` and `units`, so the element gives two columns:

| path from the row | column |
|---|---|
| element "Weight" → `value` (adds nothing) → `magnitude` | `weight_magnitude` |
| element "Weight" → `value` (adds nothing) → `units` | `weight_units` |

"State of dress" holds a DV_CODED_TEXT. Its text is in `value`, and its code is in `defining_code`, which adds nothing to the name:

| path from the row | column |
|---|---|
| element "State of dress" → `value` | `state_of_dress` |
| element "State of dress" → `value` → `defining_code` (adds nothing) → `code_string` | `state_of_dress_code_string` |
| element "State of dress" → `value` → `defining_code` (adds nothing) → `terminology_id` | `state_of_dress_terminology_id` |

The same rule names the columns of the fixed tables:

| path in the Reference Model | column |
|---|---|
| `COMPOSITION.context` (adds nothing) → `start_time` → `value` | `start_time` |
| `COMPOSITION.composer` → `name` | `composer_name` |
| `EHR.ehr_status` (adds nothing) → `subject` → `external_ref` (adds nothing) → `id` → `value` | `subject_id` |

The names come from the Reference Model and the template. A reader who knows the Reference Model can predict them, and a reader who does not can still read them.

### 9.3 An object that repeats is its own table

When an attribute can hold more than one object, those objects go in a table of their own, below the table of the parent. Each object is one row.

The table is named `<parent table>_<name>`. The name is the node's name in the template, or the attribute's name when the template does not name it. The table always has these columns:

| column | logical type | required | holds |
|---|---|---|---|
| `id` | string | yes | the key of the row |
| `<parent table>_id` | string | yes | a foreign key to the parent row |
| `position` | integer | yes | the order of the row among the rows of the same parent, from 0 |

`(<parent table>_id, position)` is unique. The type of the container decides the third column. A `List` or an `Array` keeps its order in `position`. A `Set` has no order, so its table has no `position`. A `Hash` has a `key` column in place of `position`, unique within one parent.

In the example, "Confounding factors" is an element that repeats. Its table is `body_weight_confounding_factors`:

| column | logical type | holds |
|---|---|---|
| `id` | string | the key of the row |
| `body_weight_id` | string | the `body_weight` row it belongs to |
| `position` | integer | 0 for the first factor, 1 for the second, and so on |
| `confounding_factors` | string | the text of one factor (DV_TEXT) |

A weighing with two confounding factors has one row in `body_weight` and two rows in `body_weight_confounding_factors`:

| id | body_weight_id | position | confounding_factors |
|---|---|---|---|
| f1 | w1 | 0 | Wet nappy |
| f2 | w1 | 1 | Recent feed |

The rules apply again inside the new table. An object in a row that does not repeat merges into the row, and one that repeats is a table below it.

Entries repeat too. `COMPOSITION.content` is a list, so each entry archetype of the template is a table below `composition`, with `composition_id` and `position`. That is why `body_weight` has the column `composition_id`.

### 9.4 A reference to another object

Some attributes do not hold an object. They refer to one that is held somewhere else, with an `OBJECT_REF` or one of its subtypes. There are two cases.

When the object is a row of the same contract, the reference is a foreign key column named `<target table>_id`. A composition refers to its EHR through `VERSIONED_COMPOSITION.owner_id`, so the `composition` table has a column `ehr_id`, a foreign key to `ehr.ehr_id`.

Otherwise the reference merges like any other object, into the columns `<x>_id`, `<x>_namespace` and `<x>_type` (section 11).

### 9.5 Keys

Every table has a key named `id`, a string. The `ehr` table is the one exception. The Reference Model gives an EHR an identifier, `ehr_id`, that a producer can set, so the `ehr` table uses `ehr_id` as its key.

The contract does not say how keys are made. A producer already has keys of its own, and can use them.

### 9.6 Treatments

Appendix A gives every attribute of the Reference Model one treatment. The treatment says what happens to the attribute: whether it is in the tables, and if not, where the export gets its value.

The first five treatments are in the tables. They decide the shape of the tables:

| treatment | meaning | example |
|---|---|---|
| stored | The attribute is one column of the row. | `EVENT_CONTEXT.start_time` is the column `start_time`. |
| flattened | An object that does not repeat. Its attributes become columns of the row, with the attribute's name as a prefix (section 9.2). | `COMPOSITION.composer` gives `composer_name`. |
| flattened, no prefix | The same, without the prefix (section 9.2). | `COMPOSITION.context` gives `start_time`, not `context_start_time`. |
| own table | An object that repeats. It is a table below the row (section 9.3). | `COMPOSITION.content` gives one table per entry, such as `body_weight`. |
| foreign key | A column that points at a row of another table of the contract (section 9.4). | `composition.ehr_id` |

The other five are not in the tables. The export fills them in when it builds the composition:

| treatment | where the value comes from | example |
|---|---|---|
| from the template | the template | `archetype_node_id`, `category` |
| export setting | a setting of the export, the same for every row | `language` |
| constant | this specification | `EHR_STATUS.is_queryable` is always `true`. |
| assigned on commit | the CDR, when the export commits the data | identifiers, versions, audit details |
| left out | nowhere: the export does not write it. A later version can add it. | `COMPOSITION.links` |

### 9.7 Names from the template

Elements, clusters and entries are named after their text in the template, in the template's primary language. The text becomes snake case:

1. Symbols that carry meaning are spelled out, as separate words (see the table below).
2. Accents are removed, and letters become lowercase.
3. Each run of other characters becomes one `_`. A `_` at the start or the end is dropped.

| symbol in the text | word in the name |
|---|---|
| `≥` `≤` `>` `<` `≠` | `gte` `lte` `gt` `lt` `ne` |
| `%` | `pct` |
| `±` | `plus_minus` |
| a subscript or superscript digit, such as `₂` | the digit, such as `2` |

Then:

- A name that starts with a digit gets a `_` in front.
- A name that is an SQL reserved word gets a `_` at the end.
- A name longer than 63 bytes is cut, and gets a short hash of the full name at the end.
- Two names that come out the same are resolved by section 9.10.

| text in the template | name |
|---|---|
| State of dress | `state_of_dress` |
| SpO₂ | `spo2` |
| Stenosis ≥ 50% | `stenosis_gte_50_pct` |
| Fréquence cardiaque | `frequence_cardiaque` |
| 1 minute | `_1_minute` |
| Order | `order_` |

### 9.8 Clusters

A cluster archetype that fills a slot of the template is always a table of its own, even when the slot holds only one cluster. The table is named `<parent table>_<cluster name>`. It has the columns `id` and `<parent table>_id` of section 9.3, and `position` when the slot repeats. When the slot does not repeat, `<parent table>_id` is unique, so a parent row has at most one cluster row.

In the example, the slot "Device" is filled by the cluster "Device". Its table is `body_weight_device`:

| column | logical type | holds |
|---|---|---|
| `id` | string | the key of the row |
| `body_weight_id` | string | the `body_weight` row it belongs to; unique |
| `device_name` | string | the element "Device name" |
| `manufacturer` | string | the element "Manufacturer" |

A cluster row belongs to one parent row. Two parents never share a cluster row, and the contract has no shared table of devices, locations or people. If a template uses the same cluster archetype in two places, it gets two tables, one below each parent.

A cluster archetype holds the data of one concept, such as a device or an anatomical location. With a table of its own, its columns stay together, and they have the same shape in every template that uses the archetype.

A cluster that the archetype defines inline, without a slot, follows sections 9.2 and 9.3 like any other object. It merges into its parent when it does not repeat, and is a table when it repeats.

### 9.9 Events of an observation

An OBSERVATION holds its data in a HISTORY of events. In the tables, each row of an observation's table is one event. The export writes each row as one OBSERVATION with one EVENT.

The structures between the observation and its elements add nothing to the names. `OBSERVATION.data`, `HISTORY.events`, `EVENT.data`, `EVENT.state` and `OBSERVATION.protocol` are all flattened, no prefix. So the elements of the event's data, its state and the observation's protocol are all columns of the row, named after the elements.

The event's own attributes are columns too:

| column | logical type | required | holds |
|---|---|---|---|
| `event_type` | string | yes | the name of the event in the template, such as `Any event` or `Birth`. The column is there only when the template has more than one event. |
| `time` | timestamp | yes | `EVENT.time` |
| `width` | string | for an interval event | `INTERVAL_EVENT.width`, an ISO 8601 duration (section 10.3) |
| `math_function`, `math_function_code_string`, `math_function_terminology_id` | string | for an interval event | `INTERVAL_EVENT.math_function` (section 12.2) |

`event_type` has a `quality` rule that lists the template's event names as its valid values. If some events of the template are interval events and others are not, `width` and `math_function` are required on the rows of the interval events and empty on the others. An event that reuses the data of another event (`use_node`) uses the same columns, and only `event_type` tells the rows apart.

`HISTORY.origin` is the `time` of the row. `HISTORY.period`, `HISTORY.duration`, `HISTORY.summary` and `INTERVAL_EVENT.sample_count` are left out.

In the example, Body weight has two point events, so `body_weight` has `event_type` but no `width` or `math_function`. Its columns are:

| column | logical type | from |
|---|---|---|
| `id` | string | the key of the row |
| `composition_id` | string | the composition (section 9.3) |
| `position` | integer | the order among the composition's body weights |
| `event_type` | string | `Any event` or `Birth` |
| `time` | timestamp | `EVENT.time` |
| `weight_magnitude` | number | "Weight", the magnitude |
| `weight_units` | string | "Weight", the units: `kg` or `g` |
| `comment` | string | "Comment" |
| `state_of_dress` | string | "State of dress", the text |
| `state_of_dress_code_string` | string | "State of dress", the code |
| `state_of_dress_terminology_id` | string | "State of dress", the terminology: `local` |

A composition that records a weight at birth and another a week later has two rows:

| id | composition_id | position | event_type | time | weight_magnitude | weight_units | state_of_dress | state_of_dress_code_string | state_of_dress_terminology_id |
|---|---|---|---|---|---|---|---|---|---|
| w1 | c1 | 0 | Birth | 2026-03-01T08:15:00+01:00 | 3.4 | kg | Naked | at0011 | local |
| w2 | c1 | 1 | Any event | 2026-03-08T10:00:00+01:00 | 3.6 | kg | | | |

The export writes them as two OBSERVATIONs in the composition, each with one event. In the same way, a template that records an Apgar score at 1, 5 and 10 minutes gives three rows and three OBSERVATIONs.

### 9.10 Names that collide

Every column of a table must have a name of its own. Sometimes two columns would get the same name. Then one of them keeps the name, and the other gets a node id added after its template name.

Which one keeps the name:

1. A fixed column always keeps it. The fixed columns are the ones this specification defines: `id`, `<parent table>_id`, `position` and `key` (section 9.3), the columns of an event (section 9.9), and the columns of the `ehr` and `composition` tables (sections 13.8 and 14.4).
2. Between two columns that come from the template, the node that comes first in the template keeps it.

The node id goes right after the node's name, so all the columns of that node move together.

For example, the Blood pressure archetype has an element "Position", a DV_CODED_TEXT. Say its node id is `at0013`. Its columns would be `position`, `position_code_string` and `position_terminology_id`. But an entry table always has the fixed column `position` (section 9.3), so the element's columns become:

| node | columns |
|---|---|
| `ELEMENT` "Position" `[at0013]` | `position_at0013`, `position_at0013_code_string`, `position_at0013_terminology_id` |

The rule compares whole column names, after they are cut to 63 bytes, so a clash can come from two different elements. Suppose Body weight also had an element "Weight units", a DV_TEXT, after "Weight". Its column would be `weight_units`, the same as the units column of "Weight". "Weight" comes first and keeps the name, so the new element's column becomes `weight_units_at0030`, if its node id is `at0030`.

## 10. Foundation types

The foundation types are defined in [BASE, Foundation Types](https://specifications.openehr.org/releases/BASE/Release-1.2.0/foundation_types.html). The Reference Model builds every value from them.

### 10.1 Primitive types

| BASE type | ODCS `logicalType` | `logicalTypeOptions` | note |
|---|---|---|---|
| `Boolean` | `boolean` | | |
| `Character` | `string` | `maxLength: 1` | |
| `Integer` | `integer` | `format: i32` | |
| `Integer64` | `integer` | `format: i64` | |
| `Real` | `number` | | |
| `Double` | `number` | | |
| `String` | `string` | | |
| `Uri` | `string` | `format: uri` | |
| `Octet` | | | Only used in `Array<Octet>` for binary content, which is left out (DV_MULTIMEDIA). |

### 10.2 Terminology codes

A [`Terminology_code`](https://specifications.openehr.org/releases/BASE/Release-1.2.0/foundation_types.html#_terminology_code_class) is a code from a terminology. Release 1.1.0 of the Reference Model uses `CODE_PHRASE` for the same purpose; both take the same columns.

| columns | logical type | holds |
|---|---|---|
| `<x>_code_string` | string | the code |
| `<x>_terminology_id` | string | the terminology, such as `SNOMED-CT`, `LOINC`, `openehr` or `local` |

Both columns are set together. `terminology_version`, `uri` and `preferred_term` are left out.

A `Terminology_term` adds the text of the term, as `<x>_text`. In a data value, `DV_CODED_TEXT` carries the text in its own `value`, so its group is `<x>`, `<x>_code_string` and `<x>_terminology_id` (section 12).

### 10.3 Dates and times

| BASE type | ODCS `logicalType` | `logicalTypeOptions` |
|---|---|---|
| `Iso8601_date` | `date` | |
| `Iso8601_date_time` | `timestamp` | `timezone: true` |
| `Iso8601_time` | `time` | `timezone: true` |
| `Iso8601_duration` | `string` | `format: iso8601-duration` |
| `Iso8601_timezone` | `string` | `format: iso8601-timezone` |

openEHR allows partial dates and times, such as `2020` or `2020-05`, and times with no offset. A contract does not: a date MUST be a complete calendar date, and a date and time or a time MUST be complete and carry an offset. A producer MUST NOT complete a partial value with defaults of the engine or the session.

Partial values are rare in structured data, and no engine type holds them, so allowing them would make every date column text. That would fail the test that the tables work with the usual tools (section 3.3).

ODCS has no duration type. A duration is ISO 8601 text, such as `PT30M`.

### 10.4 Intervals

An [`Interval<T>`](https://specifications.openehr.org/releases/BASE/Release-1.2.0/foundation_types.html#_interval_class) merges its two bounds with the prefixes `lower` and `upper`: the columns of `T`, as `<x>_lower_…` and `<x>_upper_…`.

- Every bound is inclusive. `lower_included` and `upper_included` are always true.
- A null bound is unbounded. `lower_unbounded` is true when the lower columns are null, and the same for upper.
- The lower bound is not greater than the upper bound. Two quantities have the same units.

### 10.5 Containers

`List<T>`, `Array<T>`, `Set<T>` and `Hash<K, V>` hold more than one value, so each is a table of its own (section 9.3).

## 11. Identifiers

The identifiers are defined in [BASE, Base Types](https://specifications.openehr.org/releases/BASE/Release-1.2.0/base_types.html#_identification_package).

| BASE type | columns | note |
|---|---|---|
| `OBJECT_ID` and its subtypes (`HIER_OBJECT_ID`, `OBJECT_VERSION_ID`, `ARCHETYPE_ID`, `TEMPLATE_ID`, `TERMINOLOGY_ID`) | `<x>` | one string |
| `GENERIC_ID` | `<x>`, `<x>_scheme` | |
| `UID` and its subtypes (`UUID`, `ISO_OID`, `INTERNET_ID`) | `<x>` | one string |
| `OBJECT_REF`, `PARTY_REF` | `<x>_id`, `<x>_namespace`, `<x>_type` | or a foreign key, section 9.4 |
| `LOCATABLE_REF` | as `OBJECT_REF`, and `<x>_path` | |

`ARCHETYPE_ID` and `TEMPLATE_ID` describe the model, not the data, so they come from the template and have no column.

An `OBJECT_REF.namespace` MUST match `[a-zA-Z][a-zA-Z0-9_.:\/&?=+-]*`.

## 12. Data types

The data types are defined in the [Data Types Information Model](https://specifications.openehr.org/releases/RM/Release-1.1.0/data_types.html). An ELEMENT whose value is a data value gives one group of columns, named after the element.

### 12.1 Column groups

| RM type | columns | logical types | rules |
|---|---|---|---|
| DV_BOOLEAN | `<x>` | boolean | |
| DV_TEXT | `<x>` | string | |
| DV_CODED_TEXT | `<x>`, `<x>_code_string`, `<x>_terminology_id` | string | all three set together |
| DV_ORDINAL | `<x>`, `<x>_symbol`, `<x>_symbol_code_string`, `<x>_symbol_terminology_id` | integer, string | all set together |
| DV_SCALE | as DV_ORDINAL | number, string | all set together |
| DV_QUANTITY | `<x>_magnitude`, `<x>_units` | number, string | set together; units in UCUM |
| DV_COUNT | `<x>_magnitude` | integer (`i64`) | |
| DV_PROPORTION | `<x>_numerator`, `<x>_denominator`, and `<x>_type` when the template allows more than one type | number, number, integer | set together; denominator not zero; unitary: denominator 1; percent: denominator 100; fraction and integer fraction: whole numbers |
| DV_DATE | `<x>` | date | complete (10.3) |
| DV_DATE_TIME | `<x>` | timestamp | complete, with an offset (10.3) |
| DV_TIME | `<x>` | time | complete, with an offset (10.3) |
| DV_DURATION | `<x>` | string | ISO 8601 duration |
| DV_IDENTIFIER | `<x>_id`, `<x>_issuer`, `<x>_assigner`, `<x>_type` | string | `<x>_id` is set when any of the others is |
| DV_URI, DV_EHR_URI | `<x>` | string (`format: uri`) | |
| DV_PARSABLE | `<x>`, `<x>_formalism` | string | set together |
| DV_MULTIMEDIA | `<x>_uri`, `<x>_media_type_code_string`, `<x>_size`, `<x>_alternate_text` | string, string, integer, string | uri, media type and size set together |
| DV_STATE | `<x>`, `<x>_code_string`, `<x>_terminology_id`, `<x>_is_terminal` | string, boolean | all set together |
| DV_INTERVAL&lt;T&gt; | the columns of T, as `<x>_lower_…` and `<x>_upper_…` | as T | section 10.4 |
| DV_GENERAL_TIME_SPECIFICATION, DV_PERIODIC_TIME_SPECIFICATION | `<x>`, `<x>_formalism` | string | set together |
| DV_PARAGRAPH | | | not supported |

"Set together" means that the columns of the group are all null or all set. These are the attributes that the Reference Model makes mandatory in the type. A required element makes them all required.

The attributes of a data value that have no column, such as `normal_range`, `accuracy` or `mappings`, are listed in Appendix A with their reasons.

### 12.2 Text that may be coded

An element that allows both DV_TEXT and DV_CODED_TEXT is one coded group, `<x>`, `<x>_code_string` and `<x>_terminology_id`, with a looser rule: `<x>` can stand alone. A row with text and no code is a DV_TEXT. A row with a code is a DV_CODED_TEXT, and then all three columns are set.

### 12.3 Choices

An element that allows more than one other type gives one group for each type. Each group adds a suffix after `<x>`:

| RM type | suffix |
|---|---|
| DV_BOOLEAN | `_boolean` |
| DV_CODED_TEXT | `_coded_text` |
| DV_COUNT | `_count` |
| DV_DATE | `_date` |
| DV_DATE_TIME | `_date_time` |
| DV_DURATION | `_duration` |
| DV_EHR_URI | `_ehr_uri` |
| DV_IDENTIFIER | `_identifier` |
| DV_INTERVAL&lt;T&gt; | `_interval` |
| DV_MULTIMEDIA | `_multimedia` |
| DV_ORDINAL | `_ordinal` |
| DV_PARSABLE | `_parsable` |
| DV_PROPORTION | `_proportion` |
| DV_QUANTITY | `_quantity` |
| DV_SCALE | `_scale` |
| DV_TEXT | `_text` |
| DV_TIME | `_time` |
| DV_URI | `_uri` |

For example, an element "Result" that allows DV_QUANTITY and DV_COUNT gives `result_quantity_magnitude`, `result_quantity_units` and `result_count_magnitude`.

At most one group has values. When the element is required, exactly one group has values.

## 13. EHR

This section covers the EHR package of the [EHR Information Model, Release 1.1.0](https://specifications.openehr.org/releases/RM/Release-1.1.0/ehr.html#_class_descriptions). Each class is quoted from its class description, and each of its attributes is given a treatment ([section 9.6](#96-treatments)). The decisions follow section 3.3: keep what a producer knows about the subject of care, and leave to the CDR what describes the record in the CDR.

The result is one table, `ehr`, with one row for each subject of care (section 13.8). It is the same in every contract.

### 13.1 EHR

> The EHR object is the root object and access point of an EHR for a subject of care. ([EHR class](https://specifications.openehr.org/releases/RM/Release-1.1.0/ehr.html#_ehr_class))

| attribute | occurrences | type | treatment | in the contract |
|---|---|---|---|---|
| `ehr_id` | 1..1 | HIER_OBJECT_ID | stored | `ehr_id`, the key of the table. The RM recommends a UUID. A producer SHOULD give a UUID, and the export creates the EHR with that id, so that both sides use the same id. |
| `system_id` | 1..1 | HIER_OBJECT_ID | assigned on commit | The identifier of the CDR. |
| `time_created` | 1..1 | DV_DATE_TIME | assigned on commit | The time the CDR created the EHR. |
| `ehr_status` | 1..1 | OBJECT_REF | flattened, no prefix | The EHR_STATUS merges into the row (section 13.6). The RM refers to it as a versioned object; the contract holds its current state. |
| `ehr_access` | 1..1 | OBJECT_REF | assigned on commit | Access control belongs to the system that holds the data (section 3.2). |
| `compositions` | 0..* | List&lt;OBJECT_REF&gt; | own table | The rows of `composition` whose `ehr_id` is this row's `ehr_id` (section 14). |
| `contributions` | 0..* | List&lt;OBJECT_REF&gt; | assigned on commit | The change sets of a versioned repository. The contract holds the current data only. |
| `directory` | 0..1 | OBJECT_REF | left out | Folders organise compositions inside a CDR. No composition template constrains them. |
| `folders` | 0..* | List&lt;OBJECT_REF&gt; | left out | As `directory`. |

### 13.2 VERSIONED_EHR_ACCESS

> Version container for EHR_ACCESS instance. ([VERSIONED_EHR_ACCESS class](https://specifications.openehr.org/releases/RM/Release-1.1.0/ehr.html#_versioned_ehr_access_class))

Assigned on commit, as a whole, with its EHR_ACCESS.

### 13.3 EHR_ACCESS

> EHR-wide access control object. All access decisions to data in the EHR must be made in accordance with the policies and rules in this object. ([EHR_ACCESS class](https://specifications.openehr.org/releases/RM/Release-1.1.0/ehr.html#_ehr_access_class))

Assigned on commit, as a whole. The attribute `settings` and the attributes inherited from LOCATABLE describe access to the record in the CDR. The CDR creates a default EHR_ACCESS with each EHR.

### 13.4 ACCESS_CONTROL_SETTINGS

> Access Control Settings for the EHR and components. Intended to support multiple access control schemes. Currently implementation dependent. ([ACCESS_CONTROL_SETTINGS class](https://specifications.openehr.org/releases/RM/Release-1.1.0/ehr.html#_access_control_settings_class))

Assigned on commit, as a whole.

### 13.5 VERSIONED_EHR_STATUS

> Version container for EHR_STATUS instance. ([VERSIONED_EHR_STATUS class](https://specifications.openehr.org/releases/RM/Release-1.1.0/ehr.html#_versioned_ehr_status_class))

Assigned on commit. The contract holds the current state of the EHR_STATUS, flattened into the `ehr` row (section 13.6). The CDR creates its versions, and their audit details, when the EHR is committed.

### 13.6 EHR_STATUS

> Single object per EHR containing various EHR-wide status flags and settings, including whether this EHR can be queried, modified etc. This object is always modifiable, in order to change the status of the EHR as a whole. ([EHR_STATUS class](https://specifications.openehr.org/releases/RM/Release-1.1.0/ehr.html#_ehr_status_class))

| attribute | occurrences | type | treatment | in the contract |
|---|---|---|---|---|
| `subject` | 1..1 | PARTY_SELF | flattened | `subject_id` and `subject_namespace`. See below. |
| `is_queryable` | 1..1 | Boolean | constant | `true`, the default of the REST API. It is a flag of the record in the CDR, which the CDR can change. |
| `is_modifiable` | 1..1 | Boolean | constant | `true`, as `is_queryable`. |
| `other_details` | 0..1 | ITEM_STRUCTURE | left out | It is archetyped by an EHR_STATUS archetype, which is not part of the template that the contract is compiled from. |
| `name` (LOCATABLE) | 1..1 | DV_TEXT | constant | `EHR status` |
| `archetype_node_id` (LOCATABLE) | 1..1 | String | constant | `openEHR-EHR-EHR_STATUS.generic.v1` |
| `uid` (LOCATABLE) | 0..1 | UID_BASED_ID | assigned on commit | The CDR gives it on commit. |
| `archetype_details`, `links`, `feeder_audit` (LOCATABLE) | 0..1, 0..* | | left out | The EHR_STATUS archetype is not part of the template; links and feeder audit are left out everywhere ([Appendix A](#appendix-a-every-class-and-attribute)). |

The subject is a PARTY_SELF. Its one attribute, `external_ref`, is a PARTY_REF that is flattened with no prefix, so the columns are named after `subject`:

| path | treatment | in the contract |
|---|---|---|
| `subject.external_ref.id` | stored | `subject_id`: the identifier of the subject in an identity system, such as a hospital number. It is written as a GENERIC_ID whose `scheme` is the namespace. |
| `subject.external_ref.namespace` | stored | `subject_namespace`: the identity system that issued `subject_id`, such as `hospital_mrn`. |
| `subject.external_ref.type` | constant | `PERSON` |

In the Reference Model `external_ref` is optional, because "the association between patients and their records may be done elsewhere for security reasons". A contract makes it required. Without it, an exporter cannot tell which EHR in the CDR a row belongs to, and data about one subject from two producers cannot be brought together.

### 13.7 VERSIONED_COMPOSITION

> Version-controlled composition abstraction, defined by inheriting VERSIONED_OBJECT&lt;COMPOSITION&gt;. ([VERSIONED_COMPOSITION class](https://specifications.openehr.org/releases/RM/Release-1.1.0/ehr.html#_versioned_composition_class))

| attribute | occurrences | type | treatment | in the contract |
|---|---|---|---|---|
| `owner_id` (VERSIONED_OBJECT) | 1..1 | OBJECT_REF | foreign key | `composition.ehr_id`, a foreign key to `ehr.ehr_id` ([section 9.4](#94-a-reference-to-another-object)). |
| `uid` (VERSIONED_OBJECT) | 1..1 | HIER_OBJECT_ID | assigned on commit | The CDR gives the versioned composition its identifier. TBD: whether a producer may give it, as for `ehr_id`. |
| `time_created` (VERSIONED_OBJECT) | 1..1 | DV_DATE_TIME | assigned on commit | The time the CDR created it. |

A composition row holds one current state of a composition. The versions of that composition in the CDR (ORIGINAL_VERSION), the contributions that commit them (CONTRIBUTION) and their audit details (AUDIT_DETAILS) are CDR. Attestations are left out.

### 13.8 The ehr table

| column | logical type | required | from |
|---|---|---|---|
| `ehr_id` | string | yes | `EHR.ehr_id` |
| `subject_id` | string | yes | `EHR_STATUS.subject.external_ref.id` |
| `subject_namespace` | string | yes | `EHR_STATUS.subject.external_ref.namespace` |

Rules:

- `ehr_id` is the key. It SHOULD be a UUID.
- `(subject_namespace, subject_id)` MUST be unique: one subject has one EHR. The REST API finds an EHR by this pair.
- `subject_namespace` MUST match `[a-zA-Z][a-zA-Z0-9_.:\/&?=+-]*`, the namespace pattern of OBJECT_REF.

In ODCS, inside the contract that every template compiles to:

```yaml
apiVersion: v3.2.0
kind: DataContract
id: openehr-on-sql:<template id>
name: <template name>
version: 0.1.0
status: draft
schema:
  - name: ehr
    logicalType: object
    description: One EHR, the record of one subject of care.
    customProperties:
      - property: openehr
        value:
          rm_type: EHR
    properties:
      - name: ehr_id
        logicalType: string
        description: The identifier of the EHR. It should be a UUID.
        required: true
        primaryKey: true
        primaryKeyPosition: 1
        unique: true
        customProperties:
          - property: openehr
            value:
              rm_type: HIER_OBJECT_ID
              path: /ehr_id/value
      - name: subject_id
        logicalType: string
        description: The identifier of the subject of care in an identity system, such as a hospital number.
        required: true
        customProperties:
          - property: openehr
            value:
              rm_type: PARTY_REF
              path: /ehr_status/subject/external_ref/id/value
      - name: subject_namespace
        logicalType: string
        description: The identity system that issued subject_id, such as hospital_mrn.
        required: true
        logicalTypeOptions:
          pattern: '^[a-zA-Z][a-zA-Z0-9_.:\/&?=+-]*$'
        customProperties:
          - property: openehr
            value:
              rm_type: PARTY_REF
              path: /ehr_status/subject/external_ref/namespace
    quality:
      - id: ehr_one_per_subject
        description: One subject of care has one EHR.
        metric: duplicateValues
        arguments:
          properties:
            - subject_namespace
            - subject_id
        mustBe: 0
```

## 14. COMPOSITION

This section covers the composition package of the [EHR Information Model, Release 1.1.0](https://specifications.openehr.org/releases/RM/Release-1.1.0/ehr.html#_class_descriptions_2): COMPOSITION and EVENT_CONTEXT, with the PARTY_IDENTIFIED of the composer. The result is one table, `composition`, with one row for each composition (section 14.4).

The content of a composition, its entries, is in the tables of the template's content, each with a foreign key `composition_id`. They are covered in later sections.

### 14.1 COMPOSITION

> Content of one version in a VERSIONED_COMPOSITION. A Composition is considered the unit of modification of the record, the unit of transmission in record Extracts, and the unit of attestation by authorising clinicians. In this latter sense, it may be considered equivalent to a signed document. ([COMPOSITION class](https://specifications.openehr.org/releases/RM/Release-1.1.0/ehr.html#_composition_class))

| attribute | occurrences | type | treatment | in the contract |
|---|---|---|---|---|
| `language` | 1..1 | CODE_PHRASE | export setting | Default `en` (ISO_639-1). One producer writes in one language, so a column would hold the same value on every row. |
| `territory` | 1..1 | CODE_PHRASE | export setting | Default `US` (ISO_3166-1), for the same reason. |
| `category` | 1..1 | DV_CODED_TEXT | from the template | The template's constraint; else openehr `433` event. Whether a composition is an event or persistent is part of the template's design. |
| `context` | 0..1 | EVENT_CONTEXT | flattened, no prefix | The EVENT_CONTEXT merges into the row without a prefix (section 14.2). The contract always writes it, because `start_time` is required. |
| `composer` | 1..1 | PARTY_PROXY | flattened | `composer_name` (section 14.3). It is required and differs for each composition, so no template or setting can supply it. |
| `content` | 0..* | List&lt;CONTENT_ITEM&gt; | own table | One table for each entry archetype of the template, with `composition_id`. |
| `name` (LOCATABLE) | 1..1 | DV_TEXT | from the template | The name of the template's root node. |
| `archetype_node_id` (LOCATABLE) | 1..1 | String | from the template | The archetype id of the template's root. |
| `archetype_details` (LOCATABLE) | 0..1 | ARCHETYPED | from the template | The archetype id, the template id and the RM version. |
| `uid` (LOCATABLE) | 0..1 | UID_BASED_ID | assigned on commit | The CDR gives the version its uid on commit. |
| `links` (LOCATABLE) | 0..* | List&lt;LINK&gt; | left out | A link points at another composition by its URI in the CDR, which the contract does not hold. |
| `feeder_audit` (LOCATABLE) | 0..1 | FEEDER_AUDIT | left out | On export the producer's system is the feeder system, but the export does not record it yet (section 3.2). |

### 14.2 EVENT_CONTEXT

> Documents the context information of a healthcare event involving the subject of care and the health system. The context information recorded here are independent of the attributes recorded in the version audit, which document the system interaction context, i.e. the context of a user interacting with the health record system. Healthcare events include patient contacts, and any other business activity, such as pathology investigations which take place on behalf of the patient. ([EVENT_CONTEXT class](https://specifications.openehr.org/releases/RM/Release-1.1.0/ehr.html#_event_context_class))

| attribute | occurrences | type | treatment | in the contract |
|---|---|---|---|---|
| `start_time` | 1..1 | DV_DATE_TIME | stored | `start_time`: a complete date and time with an offset ([section 10.3](#103-dates-and-times)). |
| `end_time` | 0..1 | DV_DATE_TIME | stored | `end_time`, the same. |
| `setting` | 1..1 | DV_CODED_TEXT | from the template | The template's constraint; else a setting, default openehr `238` other care. |
| `other_context` | 0..1 | ITEM_STRUCTURE | flattened | The elements that the template defines under `other_context`, as columns `other_context_<element>`. |
| `location` | 0..1 | String | left out | Free text that templates rarely constrain. |
| `health_care_facility` | 0..1 | PARTY_IDENTIFIED | left out | A name and a list of identifiers. A later version can add it. |
| `participations` | 0..* | List&lt;PARTICIPATION&gt; | left out | A list of parties, each with a function, a mode and a time, would need its own table. A later version can add it. |

### 14.3 PARTY_IDENTIFIED (the composer)

> Proxy data for an identified party other than the subject of the record, minimally consisting of human-readable identifier(s), such as name, formal (and possibly computable) identifiers such as NHS number, and an optional link to external data. ([PARTY_IDENTIFIED class](https://specifications.openehr.org/releases/RM/Release-1.1.0/common.html#_party_identified_class))

| attribute | occurrences | type | treatment | in the contract |
|---|---|---|---|---|
| `name` | 0..1 | String | stored | `composer_name`. Required in a contract, because a PARTY_IDENTIFIED must have a name, an identifier or an external reference, and the contract holds only the name. |
| `identifiers` | 0..* | List&lt;DV_IDENTIFIER&gt; | left out | A list of identifiers would need its own table. |
| `external_ref` (PARTY_PROXY) | 0..1 | PARTY_REF | left out | A reference into a demographic service that the producer may not have. |

The composer is always a PARTY_IDENTIFIED. A composition whose composer is the patient (PARTY_SELF) is not supported yet.

### 14.4 The composition table

| column | logical type | required | from |
|---|---|---|---|
| `id` | string | yes | the key of the row |
| `ehr_id` | string | yes | `VERSIONED_COMPOSITION.owner_id`: a foreign key to `ehr.ehr_id` |
| `start_time` | timestamp | yes | `COMPOSITION.context.start_time` |
| `end_time` | timestamp | no | `COMPOSITION.context.end_time` |
| `composer_name` | string | yes | `COMPOSITION.composer.name` |
| `other_context_*` | | | the elements of `COMPOSITION.context.other_context` that the template defines |

In ODCS, after the `ehr` table:

```yaml
  - name: composition
    logicalType: object
    description: One composition of the template.
    customProperties:
      - property: openehr
        value:
          rm_type: COMPOSITION
          archetype_id: <the archetype id of the template's root>
    properties:
      - name: id
        logicalType: string
        description: The key of the row. The CDR gives the composition its own uid.
        required: true
        primaryKey: true
        primaryKeyPosition: 1
        unique: true
      - name: ehr_id
        logicalType: string
        description: The EHR that the composition belongs to.
        required: true
        relationships:
          - type: foreignKey
            to: ehr.ehr_id
      - name: start_time
        logicalType: timestamp
        logicalTypeOptions:
          timezone: true
        description: The start of the clinical session.
        required: true
        customProperties:
          - property: openehr
            value:
              rm_type: DV_DATE_TIME
              path: /context/start_time
      - name: end_time
        logicalType: timestamp
        logicalTypeOptions:
          timezone: true
        description: The end of the clinical session.
        required: false
        customProperties:
          - property: openehr
            value:
              rm_type: DV_DATE_TIME
              path: /context/end_time
      - name: composer_name
        logicalType: string
        description: The name of the person primarily responsible for the content of the composition.
        required: true
        customProperties:
          - property: openehr
            value:
              rm_type: PARTY_IDENTIFIED
              path: /composer/name
```

## 15. Constraints and validation

The rules of a contract come from three places: the Reference Model, the template, and the shape of the contract itself. Each rule is written in ODCS, so that any tool that runs ODCS rules can test a target (section 8.2).

| rule | from | in ODCS |
|---|---|---|
| a table exists, with every column, and each column has its logical type | the contract | a schema object, its properties and their `logicalType` |
| a key | the contract | `primaryKey: true` and `unique: true` |
| a foreign key | the contract | `relationships` with `type: foreignKey` |
| a combination is unique, such as `(<parent>_id, position)` or `(subject_namespace, subject_id)` | the contract | a schema-level `quality` rule with `metric: duplicateValues` and `arguments.properties` |
| a column is required | the template: an element whose lower occurrence is at least 1, in a container that is required too; the RM: a mandatory attribute of a required group | `required: true` |
| allowed values: codes, units, ordinals, event names | the template: a list of codes, the units of a quantity, the values of an ordinal | a `quality` rule with `metric: invalidValues`, `arguments.validValues` and `mustBe: 0` |
| a pattern | the template: a string pattern; the RM: the namespace pattern | `logicalTypeOptions.pattern` |
| a range | the template: the range of an integer, a real, a count or a date | `logicalTypeOptions.minimum` and `maximum` |
| a rule that reads more than one column | the RM: columns set together, a denominator that is not zero, the bounds of an interval, at most one group of a choice; the template: a range for each unit of a quantity, an element that is required inside an optional cluster | a `quality` rule with `type: sql`, a query that counts the rows that break it, and `mustBe: 0` |

A value set that the template lists as codes becomes allowed values. A binding to an external terminology, such as a SNOMED CT subset or a value set given by a URI, is not checked against that terminology: the contract checks only that `<x>_terminology_id` is the bound terminology. Validation against an external terminology is out of scope for now (section 7).

A rule that reads more than one column is written in a portable subset of SQL: comparison, `between`, `in`, `is null`, `and`, `or`, `not`, `case`, `count` and `floor`. It names its table as `{object}`. For example, the columns of a quantity are set together:

```yaml
quality:
  - id: weight_set_together
    description: The magnitude and the units of Weight are both set, or both null.
    type: sql
    query: |
      SELECT COUNT(*) FROM {object}
      WHERE (weight_magnitude IS NULL) <> (weight_units IS NULL)
    mustBe: 0
```

### 15.1 Conformance of the data

Data conforms to a contract when every rule of the contract passes on it: every table and column exists with its logical type, and no row breaks a rule.

Conforming data is not yet a valid composition in every case. The CDR validates every composition against the template when it is committed (section 16), and that stays the last check.

## 16. Conversion to openEHR

The export reads the conforming tables and the template, and commits one composition for each row of `composition` to a CDR through the openEHR REST API.

### 16.1 Steps

1. **Template.** `POST /definition/template/adl1.4` with the template. A response of 201 (created) or 409 (already there) is success.
2. **EHR.** For each row of `ehr` that a composition row refers to: `PUT /ehr/{ehr_id}` with the EHR_STATUS of section 16.2. If the EHR exists already, `GET /ehr/{ehr_id}` and check that its subject is the row's subject; a different subject is a failure of every composition of that EHR.
3. **Composition.** For each row of `composition`: build the COMPOSITION (section 16.3) and `POST /ehr/{ehr_id}/composition`.
4. **Ledger.** Record `composition.id`, with the uid that the CDR returned. A later export skips the rows that the ledger has.

### 16.2 The EHR_STATUS

The export builds the EHR_STATUS of an `ehr` row from the row and from the treatments of section 13.6:

```json
{
  "_type": "EHR_STATUS",
  "archetype_node_id": "openEHR-EHR-EHR_STATUS.generic.v1",
  "name": { "_type": "DV_TEXT", "value": "EHR status" },
  "subject": {
    "_type": "PARTY_SELF",
    "external_ref": {
      "_type": "PARTY_REF",
      "id": { "_type": "GENERIC_ID", "value": "<subject_id>", "scheme": "<subject_namespace>" },
      "namespace": "<subject_namespace>",
      "type": "PERSON"
    }
  },
  "is_queryable": true,
  "is_modifiable": true
}
```

### 16.3 The COMPOSITION

The export builds the header of a COMPOSITION from its row, the template and the settings of the export, as sections 14.1 to 14.3 say:

```json
{
  "_type": "COMPOSITION",
  "name": { "_type": "DV_TEXT", "value": "<the template's root node name>" },
  "archetype_node_id": "<the archetype id of the template's root>",
  "archetype_details": {
    "archetype_id": { "value": "<the archetype id of the template's root>" },
    "template_id": { "value": "<the template id>" },
    "rm_version": "1.1.0"
  },
  "language": { "terminology_id": { "value": "ISO_639-1" }, "code_string": "<setting, default en>" },
  "territory": { "terminology_id": { "value": "ISO_3166-1" }, "code_string": "<setting, default US>" },
  "category": { "_type": "DV_CODED_TEXT", "value": "event", "defining_code": { "terminology_id": { "value": "openehr" }, "code_string": "433" } },
  "composer": { "_type": "PARTY_IDENTIFIED", "name": "<composer_name>" },
  "context": {
    "start_time": { "value": "<start_time>" },
    "end_time": { "value": "<end_time, when it is set>" },
    "setting": { "_type": "DV_CODED_TEXT", "value": "other care", "defining_code": { "terminology_id": { "value": "openehr" }, "code_string": "238" } },
    "other_context": "<built from the other_context_* columns>"
  },
  "content": "<built from the tables of the template's content>"
}
```

The category and the setting are the template's constraints when it has them; the values above are the defaults. A date and time is written as ISO 8601 with the offset that the value carries.

How the content and `other_context` are built from their tables is covered in later sections.

## Appendix A. Every class and attribute

This appendix is generated from the BMM files of RM 1.1.0 and BASE 1.2.0 (`sources/openehr-bmm/`) and from the decisions in [`rm-decisions.yaml`](rm-decisions.yaml). Edit the decisions, not this appendix, and run `node scripts/rm-appendix.ts`. The script fails if an attribute of a listed class has no decision.

For each class: the first paragraph of its description in the Reference Model, then every attribute, its own first and then the inherited ones, with the class it comes from.

<!-- BEGIN GENERATED APPENDIX: node scripts/rm-appendix.ts -->

### Foundation types

#### Terminology_code

> Primitive type representing a standalone reference to a terminology concept, in the form of a terminology identifier, optional version, and a code or code string from the terminology.

| attribute | from | occurrences | type | treatment | columns | reason |
|---|---|---|---|---|---|---|
| `terminology_id` |  | 1..1 | `String` | stored | `<x>_terminology_id` | The terminology that the code comes from. |
| `terminology_version` |  | 0..1 | `String` | left out |  | The template names the terminology. A version per value is rarely known by a producer. |
| `code_string` |  | 1..1 | `String` | stored | `<x>_code_string` | The code. |
| `uri` |  | 0..1 | `Uri` | left out |  | The URI is derived from the terminology and the code. |

#### Terminology_term

> Leaf type representing a standalone term from a terminology, which consists of the term text and the code, i.e. a concept reference.

| attribute | from | occurrences | type | treatment | columns | reason |
|---|---|---|---|---|---|---|
| `concept` |  | 1..1 | `Terminology_code` | flattened, no prefix |  | The code merges into the term without a prefix. |
| `text` |  | 1..1 | `String` | stored | `<x>_text` | The text of the term. |

#### Interval (abstract)

> Interval abstraction, featuring upper and lower limits that may be open or closed, included or not included.

| attribute | from | occurrences | type | treatment | columns | reason |
|---|---|---|---|---|---|---|
| `lower` |  | 0..1 | `T` | flattened | `<x>_lower_*` | The columns of the bound type, with the prefix lower. |
| `upper` |  | 0..1 | `T` | flattened | `<x>_upper_*` | The columns of the bound type, with the prefix upper. |
| `lower_unbounded` |  | 1..1 | `Boolean` | constant |  | True when the lower columns are null. |
| `upper_unbounded` |  | 1..1 | `Boolean` | constant |  | True when the upper columns are null. |
| `lower_included` |  | 1..1 | `Boolean` | constant |  | True. Every bound in a contract is inclusive. |
| `upper_included` |  | 1..1 | `Boolean` | constant |  | True. Every bound in a contract is inclusive. |

### Identifiers

#### OBJECT_ID (abstract)

> Ancestor class of identifiers of informational objects. Ids may be completely meaningless, in which case their only job is to refer to something, or may carry some information to do with the identified object.

| attribute | from | occurrences | type | treatment | columns | reason |
|---|---|---|---|---|---|---|
| `value` |  | 1..1 | `String` | stored | `<x>` | An identifier is one string. The attribute value adds no name part. |

#### GENERIC_ID

> Generic identifier type for identifiers whose format is otherwise unknown to openEHR. Includes an attribute for naming the identification scheme (which may well be local).

Inherits from `OBJECT_ID`.

| attribute | from | occurrences | type | treatment | columns | reason |
|---|---|---|---|---|---|---|
| `scheme` |  | 1..1 | `String` | stored | `<x>_scheme` | The scheme of the identifier. |
| `value` | OBJECT_ID | 1..1 | `String` | stored | `<x>` | An identifier is one string. The attribute value adds no name part. |

#### UID (abstract)

> Abstract parent of classes representing unique identifiers which identify information entities in a durable way. UIDs only ever identify one IE in time or space and are never re-used.

| attribute | from | occurrences | type | treatment | columns | reason |
|---|---|---|---|---|---|---|
| `value` |  | 1..1 | `String` | stored | `<x>` | A UID is one string. |

#### OBJECT_REF

> Class describing a reference to another object, which may exist locally or be maintained outside the current namespace, e.g. in another service. Services are usually external, e.g. available in a LAN (including on the same host) or the internet via Corba, SOAP, or some other distributed protocol. However, in small systems they may be part of the same executable as the data containing the Id.

| attribute | from | occurrences | type | treatment | columns | reason |
|---|---|---|---|---|---|---|
| `namespace` |  | 1..1 | `String` | stored | `<x>_namespace` | The system in which the identifier is unique. |
| `type` |  | 1..1 | `String` | stored | `<x>_type` | The RM type of the object that is referred to. When the reference points to a table of the contract, the reference is a foreign key instead (section 9.4). |
| `id` |  | 1..1 | `OBJECT_ID` | flattened | `<x>_id` | The identifier of the object that is referred to. |

#### PARTY_REF

> Identifier for parties in a demographic or identity service. There are typically a number of subtypes of the `PARTY` class, including `PERSON`, `ORGANISATION`, etc. Abstract supertypes are allowed if the referenced object is of a type not known by the current implementation of this class (in other words, if the demographic model is changed by the addition of a new `PARTY` or `ACTOR` subtypes, valid `PARTY_REFs` can still be constructed to them).

Inherits from `OBJECT_REF`.

| attribute | from | occurrences | type | treatment | columns | reason |
|---|---|---|---|---|---|---|
| `namespace` | OBJECT_REF | 1..1 | `String` | stored | `<x>_namespace` | The system in which the identifier is unique. |
| `type` | OBJECT_REF | 1..1 | `String` | stored | `<x>_type` | The RM type of the object that is referred to. When the reference points to a table of the contract, the reference is a foreign key instead (section 9.4). |
| `id` | OBJECT_REF | 1..1 | `OBJECT_ID` | flattened | `<x>_id` | The identifier of the object that is referred to. |

#### LOCATABLE_REF

> Purpose Reference to a `LOCATABLE` instance inside the top-level content structure inside a `VERSION<T>`; the path attribute is applied to the object that `VERSION._data_` points to.

Inherits from `OBJECT_REF`.

| attribute | from | occurrences | type | treatment | columns | reason |
|---|---|---|---|---|---|---|
| `path` |  | 0..1 | `String` | stored | `<x>_path` | The path inside the object that is referred to. |
| `id` |  | 1..1 | `UID_BASED_ID` | flattened | `<x>_id` | The identifier of the object that is referred to. |
| `namespace` | OBJECT_REF | 1..1 | `String` | stored | `<x>_namespace` | The system in which the identifier is unique. |
| `type` | OBJECT_REF | 1..1 | `String` | stored | `<x>_type` | The RM type of the object that is referred to. When the reference points to a table of the contract, the reference is a foreign key instead (section 9.4). |

### Data types

#### DV_BOOLEAN

> Items which are truly boolean data, such as true/false or yes/no answers. For such data, it is important to devise the meanings (usually questions in subjective data) carefully, so that the only allowed results are in fact true or false.

Inherits from `DATA_VALUE`.

| attribute | from | occurrences | type | treatment | columns | reason |
|---|---|---|---|---|---|---|
| `value` |  | 1..1 | `Boolean` | stored | `<x>` | The value. |

#### DV_STATE

> For representing state values which obey a defined state machine, such as a variable representing the states of an instruction or care process.

Inherits from `DATA_VALUE`.

| attribute | from | occurrences | type | treatment | columns | reason |
|---|---|---|---|---|---|---|
| `value` |  | 1..1 | `DV_CODED_TEXT` | flattened | `<x>, <x>_code_string, <x>_terminology_id` | A coded text. The attribute value adds no name part. |
| `is_terminal` |  | 1..1 | `Boolean` | stored | `<x>_is_terminal` | Whether the state is terminal. |

#### DV_IDENTIFIER

> Type for representing identifiers of real-world entities. Typical identifiers include drivers licence number, social security number, veterans affairs number, prescription id, order id, and so on.

Inherits from `DATA_VALUE`.

| attribute | from | occurrences | type | treatment | columns | reason |
|---|---|---|---|---|---|---|
| `issuer` |  | 0..1 | `String` | stored | `<x>_issuer` | The authority that issued the identifier. |
| `assigner` |  | 0..1 | `String` | stored | `<x>_assigner` | The organisation that assigned the identifier. |
| `id` |  | 1..1 | `String` | stored | `<x>_id` | The identifier. |
| `type` |  | 0..1 | `String` | stored | `<x>_type` | The type of identifier. |

#### DV_TEXT

> A text item, which may contain any amount of legal characters arranged as e.g. words, sentences etc (i.e. one `DV_TEXT` may be more than one word). Visual formatting and hyperlinks may be included via markdown.

Inherits from `DATA_VALUE`.

| attribute | from | occurrences | type | treatment | columns | reason |
|---|---|---|---|---|---|---|
| `value` |  | 1..1 | `String` | stored | `<x>` | The text. |
| `hyperlink` |  | 0..1 | `DV_URI` | left out |  | Display markup. Templates rarely constrain it. |
| `formatting` |  | 0..1 | `String` | left out |  | Display markup. Templates rarely constrain it. |
| `mappings` |  | 0..* | `List<TERM_MAPPING>` | left out |  | A list of mappings to other terminologies would need its own table. Terminology mapping belongs to the producer. |
| `language` |  | 0..1 | `CODE_PHRASE` | left out |  | The language of the composition applies. |
| `encoding` |  | 0..1 | `CODE_PHRASE` | left out |  | Every value is UTF-8. |

#### DV_CODED_TEXT

> A text item whose value must be the rubric from a controlled terminology, the key (i.e. the 'code') of which is the `_defining_code_` attribute. In other words: a `DV_CODED_TEXT` is a combination of a `CODE_PHRASE` (effectively a code) and the rubric of that term, from a terminology service, in the language in which the data were authored.

Inherits from `DV_TEXT`.

| attribute | from | occurrences | type | treatment | columns | reason |
|---|---|---|---|---|---|---|
| `defining_code` |  | 1..1 | `CODE_PHRASE` | flattened, no prefix | `<x>_code_string, <x>_terminology_id` | The code merges into the coded text without a prefix, so the group is <x>, <x>_code_string and <x>_terminology_id. |
| `value` | DV_TEXT | 1..1 | `String` | stored | `<x>` | The text. |
| `hyperlink` | DV_TEXT | 0..1 | `DV_URI` | left out |  | Display markup. Templates rarely constrain it. |
| `formatting` | DV_TEXT | 0..1 | `String` | left out |  | Display markup. Templates rarely constrain it. |
| `mappings` | DV_TEXT | 0..* | `List<TERM_MAPPING>` | left out |  | A list of mappings to other terminologies would need its own table. Terminology mapping belongs to the producer. |
| `language` | DV_TEXT | 0..1 | `CODE_PHRASE` | left out |  | The language of the composition applies. |
| `encoding` | DV_TEXT | 0..1 | `CODE_PHRASE` | left out |  | Every value is UTF-8. |

#### CODE_PHRASE

> A fully coordinated (i.e. all coordination has been performed) term from a terminology service (as distinct from a particular terminology).

| attribute | from | occurrences | type | treatment | columns | reason |
|---|---|---|---|---|---|---|
| `terminology_id` |  | 1..1 | `TERMINOLOGY_ID` | flattened | `<x>_terminology_id` | A TERMINOLOGY_ID is one string. |
| `code_string` |  | 1..1 | `String` | stored | `<x>_code_string` | The code. |
| `preferred_term` |  | 0..1 | `String` | left out |  | The text of the coded text carries the term. |

#### TERM_MAPPING

> Represents a coded term mapped to a `DV_TEXT`, and the relative match of the target term with respect to the mapped item. Plain or coded text items may appear in the EHR for which one or mappings in alternative terminologies are required. Mappings are only used to enable computer processing, so they can only be instances of `DV_CODED_TEXT`.

| attribute | from | occurrences | type | treatment | columns | reason |
|---|---|---|---|---|---|---|
| `match` |  | 1..1 | `Character` | left out |  | DV_TEXT mappings are left out. |
| `purpose` |  | 0..1 | `DV_CODED_TEXT` | left out |  | DV_TEXT mappings are left out. |
| `target` |  | 1..1 | `CODE_PHRASE` | left out |  | DV_TEXT mappings are left out. |

#### DV_PARAGRAPH

> DEPRECATED: use markdown formatted `DV_TEXT` instead.

Inherits from `DATA_VALUE`.

| attribute | from | occurrences | type | treatment | columns | reason |
|---|---|---|---|---|---|---|
| `items` |  | 1..* | `List<DV_TEXT>` | left out |  | Not supported. A template that needs a paragraph can use DV_TEXT. |

#### DV_ORDERED (abstract)

> Abstract class defining the concept of ordered values, which includes ordinals as well as true quantities. It defines the functions `<` and `_is_strictly_comparable_to()_`, the latter of which must evaluate to `True` for instances being compared with the `<` function, or used as limits in the `DV_INTERVAL<T>` class.

Inherits from `DATA_VALUE`, `Ordered`.

| attribute | from | occurrences | type | treatment | columns | reason |
|---|---|---|---|---|---|---|
| `normal_status` |  | 0..1 | `CODE_PHRASE` | left out |  | Interpretation of a value. A consumer can derive it from reference ranges. |
| `normal_range` |  | 0..1 | `DV_INTERVAL` | left out |  | A range for each value would double the columns. Templates give ranges as constraints. |
| `other_reference_ranges` |  | 0..* | `List<REFERENCE_RANGE<DV_ORDERED>>` | left out |  | A list would need its own table. |

#### DV_INTERVAL

> Generic class defining an interval (i.e. range) of a comparable type. An interval is a contiguous subrange of a comparable base type. Used to define intervals of dates, times, quantities (whose units match) and so on. The type parameter, `T`, must be a descendant of the type `DV_ORDERED`, which is necessary (but not sufficient) for instances to be compared (`_strictly_comparable_` is also needed).

Inherits from `DATA_VALUE`, `Interval`.

| attribute | from | occurrences | type | treatment | columns | reason |
|---|---|---|---|---|---|---|
| `lower` | Interval | 0..1 | `T` | flattened | `<x>_lower_*` | The columns of the bound type, with the prefix lower. |
| `upper` | Interval | 0..1 | `T` | flattened | `<x>_upper_*` | The columns of the bound type, with the prefix upper. |
| `lower_unbounded` | Interval | 1..1 | `Boolean` | constant |  | True when the lower columns are null. |
| `upper_unbounded` | Interval | 1..1 | `Boolean` | constant |  | True when the upper columns are null. |
| `lower_included` | Interval | 1..1 | `Boolean` | constant |  | True. Every bound in a contract is inclusive. |
| `upper_included` | Interval | 1..1 | `Boolean` | constant |  | True. Every bound in a contract is inclusive. |

#### REFERENCE_RANGE

> Defines a named range to be associated with any `DV_ORDERED` datum. Each such range is particular to the patient and context, e.g. sex, age, and any other factor which affects ranges. May be used to represent normal, therapeutic, dangerous, critical etc ranges.

| attribute | from | occurrences | type | treatment | columns | reason |
|---|---|---|---|---|---|---|
| `meaning` |  | 1..1 | `DV_TEXT` | left out |  | Reference ranges are left out. |
| `range` |  | 1..1 | `DV_INTERVAL` | left out |  | Reference ranges are left out. |

#### DV_QUANTIFIED (abstract)

> Abstract class defining the concept of true quantified values, i.e. values which are not only ordered, but which have a precise magnitude.

Inherits from `DV_ORDERED`.

| attribute | from | occurrences | type | treatment | columns | reason |
|---|---|---|---|---|---|---|
| `magnitude_status` |  | 0..1 | `String` | left out |  | Values such as <5 are rare in structured data. A later version can add a column. |
| `accuracy` |  | 0..1 | `Any` | left out |  | Accuracy is a property of the device or method, rarely of a value. |
| `normal_status` | DV_ORDERED | 0..1 | `CODE_PHRASE` | left out |  | Interpretation of a value. A consumer can derive it from reference ranges. |
| `normal_range` | DV_ORDERED | 0..1 | `DV_INTERVAL` | left out |  | A range for each value would double the columns. Templates give ranges as constraints. |
| `other_reference_ranges` | DV_ORDERED | 0..* | `List<REFERENCE_RANGE<DV_ORDERED>>` | left out |  | A list would need its own table. |

#### DV_AMOUNT (abstract)

> Abstract class defining the concept of relative quantified 'amounts'. For relative quantities, the `+` and `-` operators are defined (unlike descendants of `DV_ABSOLUTE_QUANTITY`, such as the date/time types).

Inherits from `DV_QUANTIFIED`.

| attribute | from | occurrences | type | treatment | columns | reason |
|---|---|---|---|---|---|---|
| `accuracy_is_percent` |  | 0..1 | `Boolean` | left out |  | Accuracy is left out. |
| `accuracy` |  | 0..1 | `Real` | left out |  | Accuracy is left out. |
| `magnitude_status` | DV_QUANTIFIED | 0..1 | `String` | left out |  | Values such as <5 are rare in structured data. A later version can add a column. |
| `normal_status` | DV_ORDERED | 0..1 | `CODE_PHRASE` | left out |  | Interpretation of a value. A consumer can derive it from reference ranges. |
| `normal_range` | DV_ORDERED | 0..1 | `DV_INTERVAL` | left out |  | A range for each value would double the columns. Templates give ranges as constraints. |
| `other_reference_ranges` | DV_ORDERED | 0..* | `List<REFERENCE_RANGE<DV_ORDERED>>` | left out |  | A list would need its own table. |

#### DV_ABSOLUTE_QUANTITY (abstract)

> Abstract class defining the concept of quantified entities whose values are absolute with respect to an origin. Dates and Times are the main example.

Inherits from `DV_QUANTIFIED`.

| attribute | from | occurrences | type | treatment | columns | reason |
|---|---|---|---|---|---|---|
| `accuracy` |  | 0..1 | `DV_AMOUNT` | left out |  | Accuracy is left out. |
| `magnitude_status` | DV_QUANTIFIED | 0..1 | `String` | left out |  | Values such as <5 are rare in structured data. A later version can add a column. |
| `normal_status` | DV_ORDERED | 0..1 | `CODE_PHRASE` | left out |  | Interpretation of a value. A consumer can derive it from reference ranges. |
| `normal_range` | DV_ORDERED | 0..1 | `DV_INTERVAL` | left out |  | A range for each value would double the columns. Templates give ranges as constraints. |
| `other_reference_ranges` | DV_ORDERED | 0..* | `List<REFERENCE_RANGE<DV_ORDERED>>` | left out |  | A list would need its own table. |

#### DV_QUANTITY

> Quantitified type representing scientific quantities, i.e. quantities expressed as a magnitude and units. Units are expressed in the UCUM syntax (http://unitsofmeasure.org/ucum.html[Unified Code for Units of Measure (UCUM)], by Gunther Schadow and Clement J. McDonald of The Regenstrief Institute) (case-sensitive form) by default, or another system if `_units_system_` is set.

Inherits from `DV_AMOUNT`.

| attribute | from | occurrences | type | treatment | columns | reason |
|---|---|---|---|---|---|---|
| `magnitude` |  | 1..1 | `Real` | stored | `<x>_magnitude` | The number. |
| `precision` |  | 0..1 | `Integer` | from the template |  | The template's constraint. A producer does not repeat it on every row. |
| `units` |  | 1..1 | `String` | stored | `<x>_units` | The units, in UCUM. |
| `normal_range` |  | 0..1 | `DV_INTERVAL<DV_QUANTITY>` | left out |  | See DV_ORDERED. |
| `other_reference_ranges` |  | 0..* | `List<REFERENCE_RANGE<DV_QUANTITY>>` | left out |  | See DV_ORDERED. |
| `units_system` |  | 0..1 | `String` | left out |  | Units are UCUM. |
| `units_display_name` |  | 0..1 | `String` | left out |  | Display text. |
| `accuracy_is_percent` | DV_AMOUNT | 0..1 | `Boolean` | left out |  | Accuracy is left out. |
| `accuracy` | DV_AMOUNT | 0..1 | `Real` | left out |  | Accuracy is left out. |
| `magnitude_status` | DV_QUANTIFIED | 0..1 | `String` | left out |  | Values such as <5 are rare in structured data. A later version can add a column. |
| `normal_status` | DV_ORDERED | 0..1 | `CODE_PHRASE` | left out |  | Interpretation of a value. A consumer can derive it from reference ranges. |

#### DV_COUNT

> Countable quantities. Used for countable types such as pregnancies and steps (taken by a physiotherapy patient), number of cigarettes smoked in a day.

Inherits from `DV_AMOUNT`.

| attribute | from | occurrences | type | treatment | columns | reason |
|---|---|---|---|---|---|---|
| `magnitude` |  | 1..1 | `Integer64` | stored | `<x>_magnitude` | The count. |
| `normal_range` |  | 0..1 | `DV_INTERVAL<DV_COUNT>` | left out |  | See DV_ORDERED. |
| `other_reference_ranges` |  | 0..* | `List<REFERENCE_RANGE<DV_COUNT>>` | left out |  | See DV_ORDERED. |
| `accuracy_is_percent` | DV_AMOUNT | 0..1 | `Boolean` | left out |  | Accuracy is left out. |
| `accuracy` | DV_AMOUNT | 0..1 | `Real` | left out |  | Accuracy is left out. |
| `magnitude_status` | DV_QUANTIFIED | 0..1 | `String` | left out |  | Values such as <5 are rare in structured data. A later version can add a column. |
| `normal_status` | DV_ORDERED | 0..1 | `CODE_PHRASE` | left out |  | Interpretation of a value. A consumer can derive it from reference ranges. |

#### DV_PROPORTION

> Models a ratio of values, i.e. where the numerator and denominator are both pure numbers. The `_valid_proportion_kind_` property of the `PROPORTION_KIND` class is used to control the type attribute to be one of a defined set.

Inherits from `PROPORTION_KIND`, `DV_AMOUNT`.

| attribute | from | occurrences | type | treatment | columns | reason |
|---|---|---|---|---|---|---|
| `numerator` |  | 1..1 | `Real` | stored | `<x>_numerator` | The numerator. |
| `denominator` |  | 1..1 | `Real` | stored | `<x>_denominator` | The denominator. |
| `type` |  | 1..1 | `Integer` | from the template | `<x>_type` | The template's constraint when it allows one type. When it allows more than one, a column. |
| `precision` |  | 0..1 | `Integer` | from the template |  | The template's constraint. |
| `normal_range` |  | 0..1 | `DV_INTERVAL<DV_PROPORTION>` | left out |  | See DV_ORDERED. |
| `other_reference_ranges` |  | 0..* | `List<REFERENCE_RANGE<DV_PROPORTION>>` | left out |  | See DV_ORDERED. |
| `accuracy_is_percent` | DV_AMOUNT | 0..1 | `Boolean` | left out |  | Accuracy is left out. |
| `accuracy` | DV_AMOUNT | 0..1 | `Real` | left out |  | Accuracy is left out. |
| `magnitude_status` | DV_QUANTIFIED | 0..1 | `String` | left out |  | Values such as <5 are rare in structured data. A later version can add a column. |
| `normal_status` | DV_ORDERED | 0..1 | `CODE_PHRASE` | left out |  | Interpretation of a value. A consumer can derive it from reference ranges. |

#### DV_ORDINAL

> A data type that represents integral score values, e.g. pain, Apgar values, etc, where there is:

Inherits from `DV_ORDERED`.

| attribute | from | occurrences | type | treatment | columns | reason |
|---|---|---|---|---|---|---|
| `symbol` |  | 1..1 | `DV_CODED_TEXT` | flattened | `<x>_symbol, <x>_symbol_code_string, <x>_symbol_terminology_id` | The coded text of the ordinal. |
| `value` |  | 1..1 | `Integer` | stored | `<x>` | The ordinal number. The attribute value adds no name part. |
| `normal_status` | DV_ORDERED | 0..1 | `CODE_PHRASE` | left out |  | Interpretation of a value. A consumer can derive it from reference ranges. |
| `normal_range` | DV_ORDERED | 0..1 | `DV_INTERVAL` | left out |  | A range for each value would double the columns. Templates give ranges as constraints. |
| `other_reference_ranges` | DV_ORDERED | 0..* | `List<REFERENCE_RANGE<DV_ORDERED>>` | left out |  | A list would need its own table. |

#### DV_SCALE

> A data type that represents scale values, where there is:

Inherits from `DV_ORDERED`.

| attribute | from | occurrences | type | treatment | columns | reason |
|---|---|---|---|---|---|---|
| `symbol` |  | 1..1 | `DV_CODED_TEXT` | flattened | `<x>_symbol, <x>_symbol_code_string, <x>_symbol_terminology_id` | The coded text of the scale value. |
| `value` |  | 1..1 | `Real` | stored | `<x>` | The scale value. |
| `normal_status` | DV_ORDERED | 0..1 | `CODE_PHRASE` | left out |  | Interpretation of a value. A consumer can derive it from reference ranges. |
| `normal_range` | DV_ORDERED | 0..1 | `DV_INTERVAL` | left out |  | A range for each value would double the columns. Templates give ranges as constraints. |
| `other_reference_ranges` | DV_ORDERED | 0..* | `List<REFERENCE_RANGE<DV_ORDERED>>` | left out |  | A list would need its own table. |

#### DV_TEMPORAL (abstract)

> Specialised temporal variant of `DV_ABSOLUTE_QUANTITY` whose diff type is `DV_DURATION`.

Inherits from `DV_ABSOLUTE_QUANTITY`.

| attribute | from | occurrences | type | treatment | columns | reason |
|---|---|---|---|---|---|---|
| `accuracy` |  | 0..1 | `DV_DURATION` | left out |  | Accuracy is left out. |
| `magnitude_status` | DV_QUANTIFIED | 0..1 | `String` | left out |  | Values such as <5 are rare in structured data. A later version can add a column. |
| `normal_status` | DV_ORDERED | 0..1 | `CODE_PHRASE` | left out |  | Interpretation of a value. A consumer can derive it from reference ranges. |
| `normal_range` | DV_ORDERED | 0..1 | `DV_INTERVAL` | left out |  | A range for each value would double the columns. Templates give ranges as constraints. |
| `other_reference_ranges` | DV_ORDERED | 0..* | `List<REFERENCE_RANGE<DV_ORDERED>>` | left out |  | A list would need its own table. |

#### DV_DATE

> Represents an absolute point in time, as measured on the Gregorian calendar, and specified only to the day. Semantics defined by ISO 8601. Used for recording dates in real world time. The partial form is used for approximate birth dates, dates of death, etc.

Inherits from `DV_TEMPORAL`, `Iso8601_date`.

| attribute | from | occurrences | type | treatment | columns | reason |
|---|---|---|---|---|---|---|
| `value` |  | 1..1 | `String` | stored | `<x>` | A complete date (section 10.3). |
| `accuracy` | DV_TEMPORAL | 0..1 | `DV_DURATION` | left out |  | Accuracy is left out. |
| `magnitude_status` | DV_QUANTIFIED | 0..1 | `String` | left out |  | Values such as <5 are rare in structured data. A later version can add a column. |
| `normal_status` | DV_ORDERED | 0..1 | `CODE_PHRASE` | left out |  | Interpretation of a value. A consumer can derive it from reference ranges. |
| `normal_range` | DV_ORDERED | 0..1 | `DV_INTERVAL` | left out |  | A range for each value would double the columns. Templates give ranges as constraints. |
| `other_reference_ranges` | DV_ORDERED | 0..* | `List<REFERENCE_RANGE<DV_ORDERED>>` | left out |  | A list would need its own table. |

#### DV_TIME

> Represents an absolute point in time from an origin usually interpreted as meaning the start of the current day, specified to a fraction of a second. Semantics defined by ISO 8601.

Inherits from `DV_TEMPORAL`, `Iso8601_time`.

| attribute | from | occurrences | type | treatment | columns | reason |
|---|---|---|---|---|---|---|
| `value` |  | 1..1 | `String` | stored | `<x>` | A complete time with an offset (section 10.3). |
| `accuracy` | DV_TEMPORAL | 0..1 | `DV_DURATION` | left out |  | Accuracy is left out. |
| `magnitude_status` | DV_QUANTIFIED | 0..1 | `String` | left out |  | Values such as <5 are rare in structured data. A later version can add a column. |
| `normal_status` | DV_ORDERED | 0..1 | `CODE_PHRASE` | left out |  | Interpretation of a value. A consumer can derive it from reference ranges. |
| `normal_range` | DV_ORDERED | 0..1 | `DV_INTERVAL` | left out |  | A range for each value would double the columns. Templates give ranges as constraints. |
| `other_reference_ranges` | DV_ORDERED | 0..* | `List<REFERENCE_RANGE<DV_ORDERED>>` | left out |  | A list would need its own table. |

#### DV_DATE_TIME

> Represents an absolute point in time, specified to the second. Semantics defined by ISO 8601.

Inherits from `DV_TEMPORAL`, `Iso8601_date_time`.

| attribute | from | occurrences | type | treatment | columns | reason |
|---|---|---|---|---|---|---|
| `value` |  | 1..1 | `String` | stored | `<x>` | A complete date and time with an offset (section 10.3). |
| `accuracy` | DV_TEMPORAL | 0..1 | `DV_DURATION` | left out |  | Accuracy is left out. |
| `magnitude_status` | DV_QUANTIFIED | 0..1 | `String` | left out |  | Values such as <5 are rare in structured data. A later version can add a column. |
| `normal_status` | DV_ORDERED | 0..1 | `CODE_PHRASE` | left out |  | Interpretation of a value. A consumer can derive it from reference ranges. |
| `normal_range` | DV_ORDERED | 0..1 | `DV_INTERVAL` | left out |  | A range for each value would double the columns. Templates give ranges as constraints. |
| `other_reference_ranges` | DV_ORDERED | 0..* | `List<REFERENCE_RANGE<DV_ORDERED>>` | left out |  | A list would need its own table. |

#### DV_DURATION

> Represents a period of time with respect to a notional point in time, which is not specified. A sign may be used to indicate the duration is backwards in time rather than forwards.

Inherits from `DV_AMOUNT`, `Iso8601_duration`.

| attribute | from | occurrences | type | treatment | columns | reason |
|---|---|---|---|---|---|---|
| `value` |  | 1..1 | `String` | stored | `<x>` | An ISO 8601 duration as text. |
| `accuracy_is_percent` | DV_AMOUNT | 0..1 | `Boolean` | left out |  | Accuracy is left out. |
| `accuracy` | DV_AMOUNT | 0..1 | `Real` | left out |  | Accuracy is left out. |
| `magnitude_status` | DV_QUANTIFIED | 0..1 | `String` | left out |  | Values such as <5 are rare in structured data. A later version can add a column. |
| `normal_status` | DV_ORDERED | 0..1 | `CODE_PHRASE` | left out |  | Interpretation of a value. A consumer can derive it from reference ranges. |
| `normal_range` | DV_ORDERED | 0..1 | `DV_INTERVAL` | left out |  | A range for each value would double the columns. Templates give ranges as constraints. |
| `other_reference_ranges` | DV_ORDERED | 0..* | `List<REFERENCE_RANGE<DV_ORDERED>>` | left out |  | A list would need its own table. |

#### DV_ENCAPSULATED (abstract)

> Abstract class defining the common meta-data of all types of encapsulated data.

Inherits from `DATA_VALUE`.

| attribute | from | occurrences | type | treatment | columns | reason |
|---|---|---|---|---|---|---|
| `charset` |  | 0..1 | `CODE_PHRASE` | left out |  | Text is UTF-8. |
| `language` |  | 0..1 | `CODE_PHRASE` | left out |  | The language of the composition applies. |

#### DV_MULTIMEDIA

> A specialisation of `DV_ENCAPSULATED` for audiovisual and bio-signal types. Includes further metadata relating to multimedia types which are not applicable to other subtypes of `DV_ENCAPSULATED`.

Inherits from `DV_ENCAPSULATED`.

| attribute | from | occurrences | type | treatment | columns | reason |
|---|---|---|---|---|---|---|
| `alternate_text` |  | 0..1 | `String` | stored | `<x>_alternate_text` | The text to show in place of the content. |
| `uri` |  | 0..1 | `DV_URI` | flattened | `<x>_uri` | Where the content is. A DV_URI is one string. |
| `data` |  | 0..* | `Array<Octet>` | left out |  | Binary content in a row does not fit the usual tools. The content is referred to by its URI. |
| `media_type` |  | 1..1 | `CODE_PHRASE` | flattened | `<x>_media_type_code_string` | The media type. The terminology is always IANA_media-types, so it has no column. |
| `compression_algorithm` |  | 0..1 | `CODE_PHRASE` | left out |  | A property of the stored content. |
| `integrity_check` |  | 0..* | `Array<Octet>` | left out |  | A property of the stored content. |
| `integrity_check_algorithm` |  | 0..1 | `CODE_PHRASE` | left out |  | A property of the stored content. |
| `thumbnail` |  | 0..1 | `DV_MULTIMEDIA` | left out |  | A second multimedia value would double the columns. |
| `size` |  | 1..1 | `Integer` | stored | `<x>_size` | The size in bytes. |
| `charset` | DV_ENCAPSULATED | 0..1 | `CODE_PHRASE` | left out |  | Text is UTF-8. |
| `language` | DV_ENCAPSULATED | 0..1 | `CODE_PHRASE` | left out |  | The language of the composition applies. |

#### DV_PARSABLE

> Encapsulated data expressed as a parsable String. The internal model of the data item is not described in the openEHR model in common with other encapsulated types, but in this case, the form of the data is assumed to be plaintext, rather than compressed or other types of large binary data.

Inherits from `DV_ENCAPSULATED`.

| attribute | from | occurrences | type | treatment | columns | reason |
|---|---|---|---|---|---|---|
| `value` |  | 1..1 | `String` | stored | `<x>` | The text to parse. |
| `formalism` |  | 1..1 | `String` | stored | `<x>_formalism` | The syntax of the text. |
| `charset` | DV_ENCAPSULATED | 0..1 | `CODE_PHRASE` | left out |  | Text is UTF-8. |
| `language` | DV_ENCAPSULATED | 0..1 | `CODE_PHRASE` | left out |  | The language of the composition applies. |

#### DV_URI

> A reference to an object which structurally conforms to the Universal Resource Identifier (URI) RFC-3986 standard. The reference is contained in the `_value_` attribute, which is a `String`. So-called 'plain-text URIs' that contain RFC-3986 forbidden characters such as spaces etc, are allowed on the basis that they need to be RFC-3986 encoded prior to use in e.g. REST APIs or other contexts relying on machine-level conformance.

Inherits from `DATA_VALUE`.

| attribute | from | occurrences | type | treatment | columns | reason |
|---|---|---|---|---|---|---|
| `value` |  | 1..1 | `String` | stored | `<x>` | The URI. |

#### DV_EHR_URI

> A `DV_EHR_URI` is a `DV_URI` which has the scheme name 'ehr', and which can only reference items in EHRs.

Inherits from `DV_URI`.

| attribute | from | occurrences | type | treatment | columns | reason |
|---|---|---|---|---|---|---|
| `value` | DV_URI | 1..1 | `String` | stored | `<x>` | The URI. |

#### DV_TIME_SPECIFICATION (abstract)

> This is an abstract class of which all timing specifications are specialisations. Specifies points in time, possibly linked to the calendar, or a real world repeating event, such as breakfast.

Inherits from `DATA_VALUE`.

| attribute | from | occurrences | type | treatment | columns | reason |
|---|---|---|---|---|---|---|
| `value` |  | 1..1 | `DV_PARSABLE` | flattened | `<x>, <x>_formalism` | A DV_PARSABLE. The attribute value adds no name part. |

#### DV_PERIODIC_TIME_SPECIFICATION

> Specifies periodic points in time, linked to the calendar (phase-linked), or a real world repeating event, such as breakfast (event-linked). Based on the HL7v3 data types `PIVL<T>` and `EIVL<T>`.

Inherits from `DV_TIME_SPECIFICATION`.

| attribute | from | occurrences | type | treatment | columns | reason |
|---|---|---|---|---|---|---|
| `value` | DV_TIME_SPECIFICATION | 1..1 | `DV_PARSABLE` | flattened | `<x>, <x>_formalism` | A DV_PARSABLE. The attribute value adds no name part. |

#### DV_GENERAL_TIME_SPECIFICATION

> Specifies points in time in a general syntax. Based on the HL7v3 GTS data type.

Inherits from `DV_TIME_SPECIFICATION`.

| attribute | from | occurrences | type | treatment | columns | reason |
|---|---|---|---|---|---|---|
| `value` | DV_TIME_SPECIFICATION | 1..1 | `DV_PARSABLE` | flattened | `<x>, <x>_formalism` | A DV_PARSABLE. The attribute value adds no name part. |

### Common

#### LOCATABLE (abstract)

> Root class of all information model classes that can be archetyped. Most classes in the openEHR reference model inherit from the `LOCATABLE` class, which defines the idea of locatability in an archetyped structure. `LOCATABLE` defines a runtime name and an `_archetype_node_id_`.

Inherits from `PATHABLE`.

| attribute | from | occurrences | type | treatment | columns | reason |
|---|---|---|---|---|---|---|
| `name` |  | 1..1 | `DV_TEXT` | from the template |  | The name of the template node. |
| `archetype_node_id` |  | 1..1 | `String` | from the template |  | The node id, or the archetype id at an archetype root. |
| `uid` |  | 0..1 | `UID_BASED_ID` | assigned on commit |  | The CDR gives identifiers to the objects it stores. |
| `links` |  | 0..* | `List<LINK>` | left out |  | A link points at another object by its URI in the CDR, which the contract does not hold. |
| `archetype_details` |  | 0..1 | `ARCHETYPED` | from the template |  | The archetype id, the template id and the RM version. |
| `feeder_audit` |  | 0..1 | `FEEDER_AUDIT` | left out |  | The export does not record the feeder system yet (section 3.2). |

#### LINK

> The `LINK` type defines a logical relationship between two items, such as two `ENTRYs` or an `ENTRY` and a `COMPOSITION`. Links can be used across compositions, and across EHRs. Links can potentially be used between interior (i.e. non archetype root) nodes, although this probably should be prevented in archetypes. Multiple `LINKs` can be attached to the root object of any archetyped structure to give the effect of a 1->N link.

| attribute | from | occurrences | type | treatment | columns | reason |
|---|---|---|---|---|---|---|
| `meaning` |  | 1..1 | `DV_TEXT` | left out |  | Links are left out. |
| `type` |  | 1..1 | `DV_TEXT` | left out |  | Links are left out. |
| `target` |  | 1..1 | `DV_EHR_URI` | left out |  | Links are left out. |

#### FEEDER_AUDIT

> The `FEEDER_AUDIT` class defines the semantics of an audit trail which is constructed to describe the origin of data that have been transformed into openEHR form and committed to the system.

| attribute | from | occurrences | type | treatment | columns | reason |
|---|---|---|---|---|---|---|
| `originating_system_item_ids` |  | 0..* | `List<DV_IDENTIFIER>` | left out |  | Feeder audit is left out. |
| `feeder_system_item_ids` |  | 0..* | `List<DV_IDENTIFIER>` | left out |  | Feeder audit is left out. |
| `original_content` |  | 0..1 | `DV_ENCAPSULATED` | left out |  | Feeder audit is left out. |
| `originating_system_audit` |  | 1..1 | `FEEDER_AUDIT_DETAILS` | left out |  | Feeder audit is left out. |
| `feeder_system_audit` |  | 0..1 | `FEEDER_AUDIT_DETAILS` | left out |  | Feeder audit is left out. |

#### PARTY_PROXY (abstract)

> Abstract concept of a proxy description of a party, including an optional link to data for this party in a demographic or other identity management system. Sub- typed into `PARTY_IDENTIFIED` and `PARTY_SELF`.

| attribute | from | occurrences | type | treatment | columns | reason |
|---|---|---|---|---|---|---|
| `external_ref` |  | 0..1 | `PARTY_REF` | left out |  | A reference into a demographic service that the producer may not have. |

#### PARTY_SELF

> Party proxy representing the subject of the record. Used to indicate that the party is the owner of the record. May or may not have `_external_ref_` set.

Inherits from `PARTY_PROXY`.

| attribute | from | occurrences | type | treatment | columns | reason |
|---|---|---|---|---|---|---|
| `external_ref` | PARTY_PROXY | 0..1 | `PARTY_REF` | flattened, no prefix | `<x>_id, <x>_namespace` | The reference that identifies the subject. It merges without a prefix, so EHR_STATUS.subject gives subject_id and subject_namespace. |

#### PARTY_IDENTIFIED

> Proxy data for an identified party other than the subject of the record, minimally consisting of human-readable identifier(s), such as name, formal (and possibly computable) identifiers such as NHS number, and an optional link to external data. There must be at least one of name, identifier or external_ref present.

Inherits from `PARTY_PROXY`.

| attribute | from | occurrences | type | treatment | columns | reason |
|---|---|---|---|---|---|---|
| `name` |  | 0..1 | `String` | stored | `<x>_name` | The name of the party. |
| `identifiers` |  | 0..* | `List<DV_IDENTIFIER>` | left out |  | A list of identifiers would need its own table. |
| `external_ref` | PARTY_PROXY | 0..1 | `PARTY_REF` | left out |  | A reference into a demographic service that the producer may not have. |

#### PARTICIPATION

> Model of a participation of a Party (any Actor or Role) in an activity. Used to represent any participation of a Party in some activity, which is not explicitly in the model, e.g. assisting nurse. Can be used to record past or future participations.

| attribute | from | occurrences | type | treatment | columns | reason |
|---|---|---|---|---|---|---|
| `function` |  | 1..1 | `DV_TEXT` | left out |  | Participations are left out (EVENT_CONTEXT). |
| `mode` |  | 0..1 | `DV_CODED_TEXT` | left out |  | Participations are left out (EVENT_CONTEXT). |
| `performer` |  | 1..1 | `PARTY_PROXY` | left out |  | Participations are left out (EVENT_CONTEXT). |
| `time` |  | 0..1 | `DV_INTERVAL<DV_DATE_TIME>` | left out |  | Participations are left out (EVENT_CONTEXT). |

#### AUDIT_DETAILS

> The set of attributes required to document the committal of an information item to a repository.

| attribute | from | occurrences | type | treatment | columns | reason |
|---|---|---|---|---|---|---|
| `system_id` |  | 1..1 | `String` | assigned on commit |  | The CDR records how and when data is committed. |
| `time_committed` |  | 1..1 | `DV_DATE_TIME` | assigned on commit |  | The CDR records how and when data is committed. |
| `change_type` |  | 1..1 | `DV_CODED_TEXT` | assigned on commit |  | The CDR records how and when data is committed. |
| `description` |  | 0..1 | `DV_TEXT` | assigned on commit |  | The CDR records how and when data is committed. |
| `committer` |  | 1..1 | `PARTY_PROXY` | assigned on commit |  | The CDR records how and when data is committed. |

#### ATTESTATION

> Record an attestation of a party (the committer) to item(s) of record content. An attestation is an explicit signing by one healthcare agent of particular content for various particular purposes, including:

Inherits from `AUDIT_DETAILS`.

| attribute | from | occurrences | type | treatment | columns | reason |
|---|---|---|---|---|---|---|
| `attested_view` |  | 0..1 | `DV_MULTIMEDIA` | left out |  | Attestation is a signature in the CDR. A contract holds no signatures. |
| `proof` |  | 0..1 | `String` | left out |  | Attestation is a signature in the CDR. A contract holds no signatures. |
| `items` |  | 0..* | `List<DV_EHR_URI>` | left out |  | Attestation is a signature in the CDR. A contract holds no signatures. |
| `reason` |  | 1..1 | `DV_TEXT` | left out |  | Attestation is a signature in the CDR. A contract holds no signatures. |
| `is_pending` |  | 1..1 | `Boolean` | left out |  | Attestation is a signature in the CDR. A contract holds no signatures. |
| `system_id` | AUDIT_DETAILS | 1..1 | `String` | left out |  | Attestation is a signature in the CDR. A contract holds no signatures. |
| `time_committed` | AUDIT_DETAILS | 1..1 | `DV_DATE_TIME` | left out |  | Attestation is a signature in the CDR. A contract holds no signatures. |
| `change_type` | AUDIT_DETAILS | 1..1 | `DV_CODED_TEXT` | left out |  | Attestation is a signature in the CDR. A contract holds no signatures. |
| `description` | AUDIT_DETAILS | 0..1 | `DV_TEXT` | left out |  | Attestation is a signature in the CDR. A contract holds no signatures. |
| `committer` | AUDIT_DETAILS | 1..1 | `PARTY_PROXY` | left out |  | Attestation is a signature in the CDR. A contract holds no signatures. |

#### VERSIONED_OBJECT

> Version control abstraction, defining semantics for versioning one complex object.

| attribute | from | occurrences | type | treatment | columns | reason |
|---|---|---|---|---|---|---|
| `uid` |  | 1..1 | `HIER_OBJECT_ID` | assigned on commit |  | The CDR gives each versioned object its identifier. |
| `owner_id` |  | 1..1 | `OBJECT_REF` | assigned on commit |  | The EHR that owns the object. |
| `time_created` |  | 1..1 | `DV_DATE_TIME` | assigned on commit |  | The time the CDR created the object. |

#### ORIGINAL_VERSION

> A Version containing locally created content and optional attestations.

Inherits from `VERSION`.

| attribute | from | occurrences | type | treatment | columns | reason |
|---|---|---|---|---|---|---|
| `uid` |  | 1..1 | `OBJECT_VERSION_ID` | assigned on commit |  | The CDR gives each version its identifier. |
| `preceding_version_uid` |  | 0..1 | `OBJECT_VERSION_ID` | assigned on commit |  | The contract holds one current state of each object. |
| `other_input_version_uids` |  | 0..* | `List<OBJECT_VERSION_ID>` | assigned on commit |  | The contract holds one current state of each object. |
| `lifecycle_state` |  | 1..1 | `DV_CODED_TEXT` | assigned on commit |  | The REST API default, 532 complete. |
| `attestations` |  | 0..* | `List<ATTESTATION>` | left out |  | Attestation is left out. |
| `data` |  | 0..1 | `T` | flattened |  | The object of the version is the row itself. |
| `contribution` | VERSION | 1..1 | `OBJECT_REF` | assigned on commit |  | The CDR records each commit in a contribution. |
| `signature` | VERSION | 0..1 | `String` | assigned on commit |  | A signature in the CDR. |
| `commit_audit` | VERSION | 1..1 | `AUDIT_DETAILS` | assigned on commit |  | The CDR records how and when data is committed. |

#### CONTRIBUTION

> Documents a Contribution (change set) of one or more versions added to a change-controlled repository.

| attribute | from | occurrences | type | treatment | columns | reason |
|---|---|---|---|---|---|---|
| `uid` |  | 1..1 | `HIER_OBJECT_ID` | assigned on commit |  | The CDR records each commit in a contribution. |
| `versions` |  | 1..* | `List<OBJECT_REF>` | assigned on commit |  | The CDR records each commit in a contribution. |
| `audit` |  | 1..1 | `AUDIT_DETAILS` | assigned on commit |  | The CDR records each commit in a contribution. |

### EHR

#### EHR

> The EHR object is the root object and access point of an EHR for a subject of care.

| attribute | from | occurrences | type | treatment | columns | reason |
|---|---|---|---|---|---|---|
| `system_id` |  | 1..1 | `HIER_OBJECT_ID` | assigned on commit |  | The identifier of the CDR. |
| `ehr_id` |  | 1..1 | `HIER_OBJECT_ID` | stored | `ehr_id` | The key of the ehr table. A HIER_OBJECT_ID, and SHOULD be a UUID, so that the CDR can use it as given (section 13.1). |
| `contributions` |  | 0..* | `List<OBJECT_REF>` | assigned on commit |  | The change sets of a versioned repository. |
| `ehr_status` |  | 1..1 | `OBJECT_REF` | flattened, no prefix |  | The EHR_STATUS merges into the ehr row without a prefix. The RM holds it as a reference to a versioned object; the contract holds its current state. |
| `ehr_access` |  | 1..1 | `OBJECT_REF` | assigned on commit |  | Access control belongs to the system that holds the data (section 3.2). |
| `compositions` |  | 0..* | `List<OBJECT_REF>` | own table | `composition.ehr_id` | The rows of the composition table whose ehr_id is this row's ehr_id. |
| `directory` |  | 0..1 | `OBJECT_REF` | left out |  | Folders organise compositions inside a CDR. No composition template constrains them. |
| `time_created` |  | 1..1 | `DV_DATE_TIME` | assigned on commit |  | The time the CDR created the EHR. |
| `folders` |  | 0..* | `List<OBJECT_REF>` | left out |  | Folders organise compositions inside a CDR. No composition template constrains them. |

#### VERSIONED_EHR_ACCESS

> Version container for EHR_ACCESS instance.

Inherits from `VERSIONED_OBJECT`.

| attribute | from | occurrences | type | treatment | columns | reason |
|---|---|---|---|---|---|---|
| `uid` | VERSIONED_OBJECT | 1..1 | `HIER_OBJECT_ID` | assigned on commit |  | The CDR gives each versioned object its identifier. |
| `owner_id` | VERSIONED_OBJECT | 1..1 | `OBJECT_REF` | assigned on commit |  | The EHR that owns the object. |
| `time_created` | VERSIONED_OBJECT | 1..1 | `DV_DATE_TIME` | assigned on commit |  | The time the CDR created the object. |

#### EHR_ACCESS

> EHR-wide access control object. All access decisions to data in the EHR must be made in accordance with the policies and rules in this object.

Inherits from `LOCATABLE`.

| attribute | from | occurrences | type | treatment | columns | reason |
|---|---|---|---|---|---|---|
| `settings` |  | 0..1 | `ACCESS_CONTROL_SETTINGS` | assigned on commit |  | Access control belongs to the system that holds the data. The CDR creates a default EHR_ACCESS. |
| `name` | LOCATABLE | 1..1 | `DV_TEXT` | assigned on commit |  | Access control belongs to the system that holds the data. The CDR creates a default EHR_ACCESS. |
| `archetype_node_id` | LOCATABLE | 1..1 | `String` | assigned on commit |  | Access control belongs to the system that holds the data. The CDR creates a default EHR_ACCESS. |
| `uid` | LOCATABLE | 0..1 | `UID_BASED_ID` | assigned on commit |  | Access control belongs to the system that holds the data. The CDR creates a default EHR_ACCESS. |
| `links` | LOCATABLE | 0..* | `List<LINK>` | assigned on commit |  | Access control belongs to the system that holds the data. The CDR creates a default EHR_ACCESS. |
| `archetype_details` | LOCATABLE | 0..1 | `ARCHETYPED` | assigned on commit |  | Access control belongs to the system that holds the data. The CDR creates a default EHR_ACCESS. |
| `feeder_audit` | LOCATABLE | 0..1 | `FEEDER_AUDIT` | assigned on commit |  | Access control belongs to the system that holds the data. The CDR creates a default EHR_ACCESS. |

#### ACCESS_CONTROL_SETTINGS (abstract)

> Access Control Settings for the EHR and components. Intended to support multiple access control schemes. Currently implementation dependent.

No attributes. assigned on commit: Access control belongs to the system that holds the data.

#### VERSIONED_EHR_STATUS

> Version container for EHR_STATUS instance.

Inherits from `VERSIONED_OBJECT`.

| attribute | from | occurrences | type | treatment | columns | reason |
|---|---|---|---|---|---|---|
| `uid` | VERSIONED_OBJECT | 1..1 | `HIER_OBJECT_ID` | assigned on commit |  | The CDR gives each versioned object its identifier. |
| `owner_id` | VERSIONED_OBJECT | 1..1 | `OBJECT_REF` | assigned on commit |  | The EHR that owns the object. |
| `time_created` | VERSIONED_OBJECT | 1..1 | `DV_DATE_TIME` | assigned on commit |  | The time the CDR created the object. |

#### EHR_STATUS

> Single object per EHR containing various EHR-wide status flags and settings, including whether this EHR can be queried, modified etc. This object is always modifiable, in order to change the status of the EHR as a whole.

Inherits from `LOCATABLE`.

| attribute | from | occurrences | type | treatment | columns | reason |
|---|---|---|---|---|---|---|
| `subject` |  | 1..1 | `PARTY_SELF` | flattened | `subject_id, subject_namespace` | The subject of care, as a PARTY_SELF whose external_ref merges without a prefix. Its id is written as a GENERIC_ID whose scheme is the namespace, and its type is fixed as PERSON. Required in a contract (section 13.6). |
| `is_queryable` |  | 1..1 | `Boolean` | constant |  | True, the default of the REST API. A flag of the record in the CDR. |
| `is_modifiable` |  | 1..1 | `Boolean` | constant |  | True, the default of the REST API. A flag of the record in the CDR. |
| `other_details` |  | 0..1 | `ITEM_STRUCTURE` | left out |  | Archetyped by an EHR_STATUS archetype, which is not part of the composition template. |
| `name` | LOCATABLE | 1..1 | `DV_TEXT` | constant |  | EHR status |
| `archetype_node_id` | LOCATABLE | 1..1 | `String` | constant |  | openEHR-EHR-EHR_STATUS.generic.v1 |
| `uid` | LOCATABLE | 0..1 | `UID_BASED_ID` | assigned on commit |  | The CDR gives identifiers to the objects it stores. |
| `links` | LOCATABLE | 0..* | `List<LINK>` | left out |  | A link points at another object by its URI in the CDR, which the contract does not hold. |
| `archetype_details` | LOCATABLE | 0..1 | `ARCHETYPED` | left out |  | The EHR_STATUS archetype is not part of the template. |
| `feeder_audit` | LOCATABLE | 0..1 | `FEEDER_AUDIT` | left out |  | The export does not record the feeder system yet (section 3.2). |

#### VERSIONED_COMPOSITION

> Version-controlled composition abstraction, defined by inheriting `VERSIONED_OBJECT<COMPOSITION>`.

Inherits from `VERSIONED_OBJECT`.

| attribute | from | occurrences | type | treatment | columns | reason |
|---|---|---|---|---|---|---|
| `uid` | VERSIONED_OBJECT | 1..1 | `HIER_OBJECT_ID` | assigned on commit |  | The CDR gives each versioned object its identifier. |
| `owner_id` | VERSIONED_OBJECT | 1..1 | `OBJECT_REF` | foreign key | `composition.ehr_id` | The EHR of the composition, as a foreign key to ehr.ehr_id. |
| `time_created` | VERSIONED_OBJECT | 1..1 | `DV_DATE_TIME` | assigned on commit |  | The time the CDR created the object. |

### Composition

#### COMPOSITION

> Content of one version in a `VERSIONED_COMPOSITION`. A Composition is considered the unit of modification of the record, the unit of transmission in record Extracts, and the unit of attestation by authorising clinicians. In this latter sense, it may be considered equivalent to a signed document.

Inherits from `LOCATABLE`.

| attribute | from | occurrences | type | treatment | columns | reason |
|---|---|---|---|---|---|---|
| `language` |  | 1..1 | `CODE_PHRASE` | export setting |  | Default en (ISO_639-1). One producer writes in one language. |
| `territory` |  | 1..1 | `CODE_PHRASE` | export setting |  | Default US (ISO_3166-1). One producer works in one territory. |
| `category` |  | 1..1 | `DV_CODED_TEXT` | from the template |  | The template's constraint; else openehr 433 event. |
| `context` |  | 0..1 | `EVENT_CONTEXT` | flattened, no prefix |  | The EVENT_CONTEXT merges into the composition row without a prefix. |
| `composer` |  | 1..1 | `PARTY_PROXY` | flattened | `composer_name` | A PARTY_IDENTIFIED. Required, and different for each composition. |
| `content` |  | 0..* | `List<CONTENT_ITEM>` | own table | `<entry table>.composition_id` | One table for each entry archetype of the template. |
| `name` | LOCATABLE | 1..1 | `DV_TEXT` | from the template |  | The name of the template node. |
| `archetype_node_id` | LOCATABLE | 1..1 | `String` | from the template |  | The node id, or the archetype id at an archetype root. |
| `uid` | LOCATABLE | 0..1 | `UID_BASED_ID` | assigned on commit |  | The CDR gives identifiers to the objects it stores. |
| `links` | LOCATABLE | 0..* | `List<LINK>` | left out |  | A link points at another object by its URI in the CDR, which the contract does not hold. |
| `archetype_details` | LOCATABLE | 0..1 | `ARCHETYPED` | from the template |  | The archetype id, the template id and the RM version. |
| `feeder_audit` | LOCATABLE | 0..1 | `FEEDER_AUDIT` | left out |  | The export does not record the feeder system yet (section 3.2). |

#### EVENT_CONTEXT

> Documents the context information of a healthcare event involving the subject of care and the health system. The context information recorded here are independent of the attributes recorded in the version audit, which document the system interaction context, i.e. the context of a user interacting with the health record system. Healthcare events include patient contacts, and any other business activity, such as pathology investigations which take place on behalf of the patient.

Inherits from `PATHABLE`.

| attribute | from | occurrences | type | treatment | columns | reason |
|---|---|---|---|---|---|---|
| `start_time` |  | 1..1 | `DV_DATE_TIME` | stored | `start_time` | The start of the clinical session. |
| `end_time` |  | 0..1 | `DV_DATE_TIME` | stored | `end_time` | The end of the clinical session. |
| `location` |  | 0..1 | `String` | left out |  | Free text that templates rarely constrain. |
| `setting` |  | 1..1 | `DV_CODED_TEXT` | from the template |  | The template's constraint; else a setting, default openehr 238 other care. |
| `other_context` |  | 0..1 | `ITEM_STRUCTURE` | flattened | `other_context_*` | The elements that the template defines. |
| `health_care_facility` |  | 0..1 | `PARTY_IDENTIFIED` | left out |  | A PARTY_IDENTIFIED with a list of identifiers. |
| `participations` |  | 0..* | `List<PARTICIPATION>` | left out |  | A list of parties would need its own table. |

<!-- END GENERATED APPENDIX -->
