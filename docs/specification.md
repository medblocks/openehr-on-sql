# openEHR on SQL

Status: working draft 0.1.

## 1. Preface

### 1.1 Purpose

openEHR on SQL expresses openEHR operational templates as **data contracts**: sets of tables with typed columns, keys, value sets and rules that any SQL engine can hold and any data team can implement. Data that conforms to the data contract can be exported, without loss of anything the contract holds, as valid canonical COMPOSITIONs into any openEHR CDR.

This specification has three parts (section 4):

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
- **Contract**: the set of tables that one template compiles to, with their columns, keys and rules. Sections 9 to 14 define it.
- **Table**: a set of rows with named columns that an engine can query, whether it is stored as a table or defined as a view. In ODCS terms, a schema object. The contract does not say which one a producer uses (section 8.1).
- **Contract template**: the maximal template for one use case, from which a contract is compiled. It covers everything the use case needs to represent, so every narrower template for the same use case fits within it (section 5).
- **Producer**: the party that publishes data conforming to a contract and is accountable for its conformance, in the sense of ODCS. In openEHR terms, it operates an originating or intermediate system of the feeder chain (Common IM §3.1.3). A role, not a kind of organisation (section 3.2).
- **Consumer**: a party that reads conforming data and relies on the contract, including the exporter and the CDR it commits to.
- **Vendor**: a supplier of a clinical system or a CDR. A vendor is a producer only when it publishes conforming data.
- **CDR**: an openEHR Clinical Data Repository that implements the REST API.
- **Engine**: the database or data lake engine that holds the tables, such as PostgreSQL, DuckDB, Databricks, Snowflake or BigQuery.
- **Data lake**: any analytical data platform in which an organisation brings together data copied from many sources, to transform and query it. This includes a data warehouse (structured tables, optimised for queries), a data lake in the narrow sense (raw files in cheap object storage) and a lakehouse (both: open table formats such as Apache Iceberg on object storage, queried with SQL). Examples are Databricks, Snowflake, BigQuery and Microsoft Fabric. This document uses "data lake" for all three. A data lake is analytical. It is not the system in which clinical work is recorded.

### 1.5 Status

This is a working draft. Points in this document and in the specification that are not yet settled are marked **TBD**.

### 1.6 Feedback

Feedback goes to the issues of the repository on GitHub: <https://github.com/medblocks/openehr-on-sql/issues>.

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
- **ELT has replaced ETL.** Raw data is loaded first, then transformed inside the platform with versioned, tested SQL, with lineage and documentation. The transformations are usually arranged in layers. The most common arrangement is the medallion pattern: raw copies of source data (bronze) are refined into cleaned, conformed models (silver), and then into tables shaped for a use case (gold).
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
- **Projected:** generic containers become rows and columns, and node identifiers become readable names. Paths stay in the template, where the export finds them.
- **Defaulted or left out:** Reference Model attributes that the contract does not hold. Each one is either derived from the template, set from configuration, or absent. The specification lists each one with its treatment and the value it takes ([section 9.6](#96-treatments) and [Appendix A](#appendix-a-every-class-and-attribute)).

Every conforming row set must export as a valid canonical COMPOSITION. Nothing the contract holds is lost, and everything it does not hold has a stated rule. That is what makes the simplification a projection of openEHR rather than a departure from it.

The export works in one direction only. A composition that uses Reference Model attributes the contract leaves out cannot be held in the contract's tables without losing those attributes. This specification accepts that trade-off on purpose. A contract that is simple enough to implement directly is worth more than one that can hold every composition the full Reference Model allows. The attributes left out are listed in [Appendix A](#appendix-a-every-class-and-attribute), and a later version can add any that prove necessary in practice.

The second test is that the tables work with the usual tools, without special effort or tribal knowledge. They fit the mental model of a regular developer: one row is one thing, a column holds one value under a readable name, keys are ordinary keys, and types are the engine's own. A SQL client, a BI tool or an ODCS validator can use the tables as they are, and a data engineer who has never read the Reference Model can write a transform into them. The openEHR knowledge that the export still needs, such as the template path of each column, stays in the template. The export reads it from there, so no producer has to know it.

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
- the meaning: the term text and description of each node, the documentation that openEHR gives each attribute of the Reference Model, and the codes and value sets the template binds;

The contract is written as one ODCS data contract, which carries it as agreed between producer and consumer: tables, columns, types, keys and quality rules. Data catalogues and data quality tools read it.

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

There is one contract template per use case, published and reviewed like an archetype. It is not written per application or per form. It is an ordinary operational template, so modellers keep their existing tools and review process (template editors, CKM). It is also the template the target CDR must hold, so exported compositions conform to the contract template, not to any one form template in the CDR (section 4.3).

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
| Simplified Formats | A related simplification of the RM for JSON. The contract applies the same idea to tables, and names the parts of a code as the FLAT format does (section 9.2). TBD: align other names and conventions where possible. |
| SQL views over a CDR | Complementary. Views expose a CDR's data as tables; this specification starts from tables and ends in a CDR. |
| FHIR, OMOP | Not replaced. Both can be sources mapped into contract tables in a data lake. |
| SQL on FHIR | A different purpose. A ViewDefinition says how data already stored as FHIR resources is flattened into tables, usually for analytics. This specification starts from the clinical models: it turns what the modeller specified in archetypes and templates into a data contract that producers conform to, wherever their data comes from. A SQL on FHIR view over a FHIR store is one way a producer could write tables that conform to a contract. The table of value set members (section 12.4) has the columns of the value set relation of SQL on FHIR's Terminology in SQL. |
| ODCS | The format of the contract, as agreed between producer and consumer, with its quality rules; the recommended means of validation. |
| SQL transformation tools | Not required. Reachable through the converters and tooling of ODCS, or by running the contract's rules as SQL. |

## 7. Scope

In scope:

- Compiling a template into a contract: tables, columns, logical and physical types, keys, rules and value sets.
- Writing the contract as an ODCS data contract.
- The definition of conforming data, validation of a target against a contract.
- Export of conforming data to an openEHR CDR that holds the same template.
- Checking codes against the FHIR value sets that the template binds, with the codes of each value set expanded from a FHIR terminology server (section 12.4).

Out of scope:

- How an application stores, versions or secures contract tables in its own transactions (section 3.2).
- How a data lake is layered, and how source data is mapped (section 3.2).
- Querying with AQL, and translating AQL to SQL.
- Demographics beyond the subject identifier.
- How the table of value set members is stored, indexed and refreshed in the place that holds the data (section 8.4).
- Value sets that are not FHIR value sets; checking that a code falls under a concept (subsumption); and concept maps. A later version may cover them. A value set that ECL defines is in scope as a FHIR implicit value set (section 12.4).

## 8. Interface

An implementation of openEHR on SQL provides four operations. Each one is defined by its inputs and its outputs. The names are illustrative; an implementation can expose the operations as a command line, a library or a service.

### 8.1 Compile

| | |
|---|---|
| input | one operational template (ADL 1.4) |
| output | one data contract, in the Open Data Contract Standard (ODCS) version 3.2.0, as YAML |

Compilation MUST be a pure function of the template: the same template gives the same contract. It MUST NOT need any other input, such as archetype files, access to CKM, or a mapping file.

The contract has the `ehr` table (section 13), the `composition` table (section 14), and the tables of the template's content. The contract holds no openEHR paths or custom properties. Which template node each column holds follows from the rules of sections 9 to 12, and the export reads the template to rebuild the compositions (section 8.3).

Each table of the contract is an ODCS schema object with `logicalType: object`. The contract does not give it a `physicalType`. Whether a producer stores it as a table or defines it as a view is a choice of the place that holds the data, not of the template, so the same contract serves both (section 3.2). Nothing in the test or the export needs a stored table: both only read. When an ODCS tool needs a `physicalType`, the producer adds it to its own copy of the contract.

Every table and column has a `description`, and every description has a source. The description is never written for the occasion:

| what it describes | its description |
|---|---|
| a table or column that holds a node of the template | the node's description in the template, in the template's language, after the node's name. A column that holds one attribute of a data value adds the documentation of that attribute (see below). |
| a table or column that holds an attribute of the Reference Model | the documentation of the class or attribute in the Reference Model, quoted from the BMM files of RM 1.1.0 and BASE 1.2.0 as it is, without the name of the class or attribute. A column that flattens a path quotes, in order, each attribute of the path that adds to its name (section 9.2), such as `EHR_STATUS.subject` and then `OBJECT_REF.id` for `subject_id`. Which attribute a column holds is stated in this specification (sections 13 and 14). |
| a column that this specification defines, such as a key | what the column is, and the section of this specification that defines it, such as "The key of the row (openEHR on SQL, section 9.5)." |

The first paragraph of the documentation is quoted, without Markdown marks. An attribute that the Reference Model does not document, such as `DV_COUNT.magnitude`, is quoted with the documentation of its class. A node of the template that has no description is described by its name, and the compiler warns. This follows section 3.3: the meaning that the modeller wrote is kept, and a reader of the contract can trace every description back to openEHR.

**A template that a contract cannot hold is refused.** The compiler MUST refuse a template that has any of these, and give no contract:

- an element that allows any data type (section 12.1);
- a data type that section 12.1 does not list, or DV_PARAGRAPH;
- an interval whose template does not say the type of its bounds (section 10.4);
- a `referenceSetUri` that is not a FHIR value set in the form of section 12.4;
- an entry, or a node in content or in a structure, of a type that sections 9 to 11 do not cover;
- an internal reference, or an event's reference, to a node that the template does not have;
- a choice that sections 9 to 11 require the contract template to close, such as an action with no completed careflow step.

The compiler names each node it refuses, with its path in the template and the section that the node breaks, so the modeller can fix the template. A contract that left such a node out would no longer hold all that the modeller specified, and a producer could not tell. This follows section 3.3 and section 5: the contract template closes the choices, and what it cannot close is a fault of the template, to be fixed in the template.

### 8.2 Test

| | |
|---|---|
| input | a contract, and a connection to the data that claims to conform to it |
| output | a result for each rule of the contract, passed or failed, with the number of rows that fail; and one overall result |

The data conforms when every rule passes (section 15). A contract that binds FHIR value sets needs their codes in the place that holds the data. When they are missing, the rules that read them fail (section 12.4). An implementation MAY use any tool that runs the rules of an ODCS contract.

The connection is a server in the sense of ODCS: an entry of a `servers` section, with its type (such as `postgres`, `duckdb`, `snowflake` or `databricks`) and where the tables are. The compiled contract has no `servers` section, because compilation depends only on the template (section 8.1) and every producer keeps its data somewhere else. A producer adds its servers to its own copy of the contract, or gives them in a separate file in the same form. Credentials are not part of a server. They are given to the tool that connects, for example in its environment variables. The same servers serve the test and the export (section 8.3), so the export reads the data exactly where the test checked it.

### 8.3 Export

| | |
|---|---|
| input | a contract, the template it was compiled from, a connection to conforming data, and a connection to a CDR through the openEHR REST API |
| output | for each composition row: committed, with the uid that the CDR gave the composition; skipped, because it was committed before; or failed, with the CDR's response |

The connection to the data is a server, as for the test (section 8.2). An export SHOULD run only on data that passes the test. Section 16 says how the export builds and commits each composition.

### 8.4 Value sets

| | |
|---|---|
| input | one or more contracts, and a FHIR terminology server |
| output | a CSV file with the codes of every value set that the contracts check codes against, in the columns of the table `value_set_member` (section 12.4), and the contracts with the number of codes of each value set pinned in them |

The implementation expands each value set with the FHIR operation `ValueSet/$expand`, and follows the pages of the expansion until it has every code. When a value set cannot be expanded, the operation fails, names each value set that failed, and writes no file. A file without one of the value sets could not pass the test anyway (section 12.4). The file is CSV because every engine and every loading tool reads it, and one file can hold the value sets of many contracts, since one table serves them all.

The operation then pins the number of codes of each value set in every contract it read, as section 12.4 describes. The contracts and the file are published together: the contract says which codes it accepts, and the file holds them. Compiling a contract again removes the pins, so the value sets are expanded again after each compile.

The producer loads the file into the place that holds the data. It can do so with its own tools, and an implementation MAY offer to load it:

| | |
|---|---|
| input | a CSV file written by the operation above, and a connection to the place that holds the data (a server, as in section 8.2) |
| output | the table `value_set_member` with the codes of the file |

A load MUST create the table when it is missing, with the columns of section 12.4. For each value set in the file, the rows of the file MUST replace the rows of that value set in the table. The rows of the other value sets MUST stay, because they belong to other contracts. A load needs a connection that may write, while the test and the export only read. How the table is indexed, who may change it, and when it is refreshed stay choices of the place that holds the data (section 3.2).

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
      │                     "Confounding factors"         DV_TEXT, 0..*, ordered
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

The attributes of a code take the names that the openEHR FLAT format gives them ([Simplified Formats](https://specifications.openehr.org/releases/ITS-REST/latest/simplified_formats.html)), `|code` and `|terminology`. `CODE_PHRASE.code_string` is `code`, and `CODE_PHRASE.terminology_id` is `terminology`. The code of an ordinal or a scale is `<x>_code` and `<x>_terminology`, without `symbol`, as in FLAT. A media type has one terminology, IANA, so the code is the media type itself: `<x>_media_type`. A developer who has written FLAT compositions reads the same names here, and `route_code` reads better than `route_code_string`. This follows the second test of section 3.3.

In the example, the element "Weight" holds a DV_QUANTITY. A quantity has a `magnitude` and `units`, so the element gives two columns:

| path from the row | column |
|---|---|
| element "Weight" → `value` (adds nothing) → `magnitude` | `weight_magnitude` |
| element "Weight" → `value` (adds nothing) → `units` | `weight_units` |

"State of dress" holds a DV_CODED_TEXT. Its text is in `value`, and its code is in `defining_code`, which adds nothing to the name. If the template bound it to codes of SNOMED CT, it would give three columns:

| path from the row | column |
|---|---|
| element "State of dress" → `value` | `state_of_dress` |
| element "State of dress" → `value` → `defining_code` (adds nothing) → `code_string`, as `code` | `state_of_dress_code` |
| element "State of dress" → `value` → `defining_code` (adds nothing) → `terminology_id`, as `terminology` | `state_of_dress_terminology` |

In the example its codes are local codes of the archetype. The template then fixes the terminology, and the text of each code says which code it is, so only `state_of_dress` is a column, holding the text (section 12.1). A value that the template fixes is never a column.

The same rule names the columns of the fixed tables:

| path in the Reference Model | column |
|---|---|
| `COMPOSITION.context` (adds nothing) → `start_time` → `value` | `start_time` |
| `COMPOSITION.composer` → `name` | `composer_name` |
| `EHR.ehr_status` (adds nothing) → `subject` → `external_ref` (adds nothing) → `id` → `value` | `subject_id` |

The names come from the Reference Model and the template, and for a code from the FLAT format. A reader who knows the Reference Model can predict them, and a reader who does not can still read them.

A template can list more objects in an attribute than the attribute's cardinality allows. The Person name archetype, for example, lists "Name type" and "Structured name" in one `items` whose cardinality is `1..1`: a name has one or the other. The objects that merge into the row each get their columns, and a rule checks that no more of them have a value than the cardinality allows. It keeps the cardinality, which section 3.3 keeps, without a column for which object the row holds.

An optional cluster that merges into its parent can have mandatory items: "Structured name" is optional, but when a name is structured it has a given name and a family name. The columns of those items cannot be required, because the cluster may be absent. So a rule checks that when any column of the cluster has a value, its mandatory items have one too. A row of a table below the cluster, such as a middle name, also gives the cluster a value, so a rule on that table checks that its parent row has the mandatory items. A mandatory item can itself have its value in a table: a given name that may repeat is a table below the row, and a row in it is the given name. Such an item has a value when any of its columns has one, or when its tables have a row for the parent row. These rules keep the occurrences of the template (section 3.3), which a CDR checks on every composition.

### 9.3 An object that repeats is its own table

When an attribute can hold more than one object, those objects go in a table of their own, below the table of the parent. Each object is one row.

The table is named `<parent table>_<name>`. The name is the node's name in the template, or the attribute's name when the template does not name it. The table has these columns:

| column | logical type | required | holds |
|---|---|---|---|
| `id` | string | yes | the key of the row |
| `<parent table>_id` | string | yes | a foreign key to the parent row |
| `position` | integer | yes | the order of the row among the rows of the same parent, from 0. Only when the order is kept, see below. |

The order is kept only when the template says that it matters: the cardinality of the attribute in the template is ordered (`is_ordered`). Then the table has `position`, and `(<parent table>_id, position)` is unique. When the template says the order does not matter, the table has no `position`, and the export writes the rows in the order of their key. A `Set` has no order, so its table never has `position`. A `Hash` has a `key` column in place of `position`, unique within one parent.

Most attributes in archetypes are not ordered, so most tables have no `position`. A producer does not fill a column that the template does not need (section 3.3). If an element of the template is named "Position", it keeps the name, and the column of this specification becomes `oe_position` (section 9.10).

In the example, "Confounding factors" is an element that repeats, in a list that the template orders. Its table is `body_weight_confounding_factors`:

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

Entries repeat too. `COMPOSITION.content` is a list, so each entry archetype of the template is a table below `composition`, with `composition_id`. That is why `body_weight` has the column `composition_id`. It has `position` only when the template orders `content` and allows the entry more than once; for an observation that the template allows once, see section 9.9. An entry's table is named after the entry alone, `body_weight` and not `composition_body_weight`. A SECTION adds nothing: the entries inside it are tables below `composition`, and the export puts them back in their sections.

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
- A name longer than 63 bytes is cut, and gets a short hash of the full name at the end. This holds for every name, also for `<parent table>_id` (section 9.3), which can pass 63 bytes when the parent's name is close to it. PostgreSQL cuts a longer name without a warning, so the contract and the table would not agree.
- Two names that come out the same are resolved by section 9.10.

| text in the template | name |
|---|---|
| State of dress | `state_of_dress` |
| SpO₂ | `spo2` |
| Stenosis ≥ 50% | `stenosis_gte_50_pct` |
| Fréquence cardiaque | `frequence_cardiaque` |
| 1 minute | `_1_minute` |
| Order | `order_` |

#### Names that the template codes

A template can constrain the name of a node to a coded text, with local codes of the archetype. The name then says what the node holds. In the TREAT registry template, a cluster of the SCORAD archetype is named "Head and neck", "Upper limbs", "Trunk" or "Lower limbs", and an element below it is named "Redness", "Thickness", "Crusting" or "Lichenification". A CDR checks such a name: it must be a DV_CODED_TEXT with one of the codes.

- When the template allows one code, or fixes the text of the name to the text of one code, the name is fixed. The table and its columns are named after that text, and the export writes the name as a DV_CODED_TEXT with that code. The contract needs no column for it.
- When the template allows several codes and fixes none, the name is a choice, and the row says which one it holds. The node gets a column `<x>_name`, a string whose valid values are the texts of the codes, where `<x>` is the name the node's columns start with. The node's table and columns are named after the first code. In a table of its own (sections 9.3 and 9.8), `<x>_name` is required. Merged into its parent (section 9.2), it is set when the node has a value, and only then.

The export writes the name as a DV_CODED_TEXT, with the code whose text the row holds and the terminology `local`. This keeps the term texts and their codes, which section 3.3 keeps, and holds them as one readable column. A name coded in an external terminology is not supported yet: the export writes it as a DV_TEXT.

### 9.8 Clusters

A cluster archetype that fills a slot of the template is always a table of its own, even when the slot holds only one cluster. The table is named `<parent table>_<cluster name>`. It has the columns `id` and `<parent table>_id` of section 9.3, and `position` when the slot repeats in an ordered list. When the slot does not repeat, `<parent table>_id` is unique, so a parent row has at most one cluster row.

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

An OBSERVATION holds its data in a HISTORY of events. In the tables, each row of an observation's table is one event. How the export groups the rows into OBSERVATIONs depends on how often the template allows the observation in one composition:

- When the template allows it once (its occurrences are `0..1` or `1..1`), the rows of one composition are the events of one OBSERVATION. The export writes them in the order of `time`. The table has `position` only when the template orders `HISTORY.events`, and then the export follows `position` instead.
- When the template allows it more than once, each row is an OBSERVATION of its own, with one EVENT.

The structures between the observation and its elements add nothing to the names. `OBSERVATION.data`, `HISTORY.events`, `EVENT.data`, `EVENT.state` and `OBSERVATION.protocol` are all flattened, no prefix. So the elements of the event's data, its state and the observation's protocol are all columns of the row, named after the elements.

An element that the template puts in more than one event is one column, shared by the rows of all those events. The element is found by its path within the event, and the path includes the node's name, as an openEHR path does (`items[at0004 and name/value='Trunk']`). Two siblings with the same node id or the same archetype, which the template names apart, are two elements, each with its own columns or table.

The event's own attributes are columns when the template leaves them open:

| column | logical type | required | holds |
|---|---|---|---|
| `event_type` | string | see below | which event of the template the row holds, by its name, such as `Any event` or `Birth`. Only when the template has more than one event. |
| `time` | timestamp | yes | `EVENT.time` |
| `width` | string | see below | `INTERVAL_EVENT.width`, an ISO 8601 duration (section 10.3). Only when an interval event of the template leaves its width open. |

Each of these columns is named `oe_<name>` when an element of the template has the same name (section 9.10).

**The event.** `event_type` has a `quality` rule that lists the template's event names as its valid values. Most rows of most observations hold the generic event of the archetype, the one whose type in the template is `EVENT` itself, such as "Any event" in Blood pressure. Its subtypes, such as an `INTERVAL_EVENT` "24 hour average" or a `POINT_EVENT` "Birth", have a fixed meaning. When the template has exactly one generic event, `event_type` is optional and an empty value means the generic event: a producer names only the special events. When it has none, or more than one, `event_type` is required. The default is found by the type of the event in the template, not by its name, because a name is a label that changes with the language and with the template. `EVENT` is abstract, so the export writes the generic event as a `POINT_EVENT`.

**The width and the math function.** An `INTERVAL_EVENT` has a `width` and a `math_function`. A template fixes both for an event such as "24 hour average": its width is `PT24H` and its function is openEHR code `146`, mean.

- `math_function` is never a column. What an interval event computes, a mean or a maximum, is the meaning of that event in the template, not a value of each row. The export writes it from the template. A template whose interval event allows more than one math function cannot be compiled: the contract template must fix it, with one event for each function (section 5).
- `width` is a column only when an interval event of the template leaves it open, such as "Maximum" in Pulse, which says over how long the maximum was taken. When every interval event fixes its width, there is no column, and the export writes the width from the template. When there is a column, a rule says that `width` is set on the rows of the events that leave it open, and on no other rows. It is required when the template has only that one event.

This follows section 3.3: a value that the template fixes is part of the model, not of the data, so the producer never writes it.

When the rows of one composition make one OBSERVATION, two more rules hold. An observation has one protocol, so the protocol's columns have the same values in every row of one composition. And each event appears in no more rows of one composition than the template allows that event.

`HISTORY.origin` is the earliest `time` of the observation's events. `HISTORY.period`, `HISTORY.duration`, `HISTORY.summary` and `INTERVAL_EVENT.sample_count` are left out.

In the example, Body weight has two events: the generic "Any event" and the point event "Birth". So `body_weight` has an optional `event_type`, and no `width`. The template does not order its events, so there is no `position`. Its columns are:

| column | logical type | from |
|---|---|---|
| `id` | string | the key of the row |
| `composition_id` | string | the composition (section 9.3) |
| `event_type` | string | `Birth`, or empty for `Any event` |
| `time` | timestamp | `EVENT.time` |
| `weight_magnitude` | number | "Weight", the magnitude |
| `weight_units` | string | "Weight", the units: `kg` or `g` |
| `comment` | string | "Comment" |
| `state_of_dress` | string | "State of dress", the text of one of its three local codes |

A composition that records a weight at birth and another a week later has two rows:

| id | composition_id | event_type | time | weight_magnitude | weight_units | state_of_dress |
|---|---|---|---|---|---|---|
| w1 | c1 | Birth | 2026-03-01T08:15:00+01:00 | 3.4 | kg | Naked |
| w2 | c1 | | 2026-03-08T10:00:00+01:00 | 3.6 | kg | |

The template allows Body weight once in a composition, so the export writes the two rows as one OBSERVATION with two events, in the order of their time: Birth, then Any event. If the template allowed Body weight more than once, each row would be an OBSERVATION of its own. In the same way, an Apgar score at 1, 5 and 10 minutes gives three rows, and one OBSERVATION with three events when the template allows the score once.

### 9.10 Names that collide

Every column of a table must have a name of its own. Sometimes two columns would get the same name. Then one of them keeps the name, and the other changes. Which one keeps it:

1. A key always keeps its name: `id` and `<parent table>_id` (section 9.3), and the columns of the `ehr` and `composition` tables (sections 13.8 and 14.4). A column of the template that would take it gets a number added after its template name, as in rule 3.
2. Between a column of the template and any other column that this specification defines, the column of the template keeps the name. The specification's column takes the prefix `oe_`. These columns are `position` and `key` (section 9.3), and `event_type`, `time` and `width` (section 9.9).
3. Between two columns that come from the template, the node that comes first in the template keeps the name. The other gets a number added right after the node's name, so all the columns of that node move together. The number is the first from 2 that gives names that clash with nothing: `_2`, then `_3`, and so on.

A number is used rather than the node id because clones of one archetype in a template, such as two "Systemic therapy" observations in different sections, share a node id: at an archetype root it is always `at0000`, so it tells a reader nothing and does not separate a third clone. A number always gives a new name. A name the template already gives is skipped, so if the template has a node named "Result 2", the second "Result" becomes `result_3`.

Rule 2 follows section 3.3. The names of the template are the names that clinicians reviewed, and a data team reads them first. The columns of this specification keep their plain names in almost every table, and take the prefix only where a clash makes them. `oe_` starts with a letter, so it is a valid name in every engine without quotes, which a leading `_` is not.

For example, the Blood pressure archetype has an element "Position". An entry table has no `position` column unless the template orders it (section 9.3), so the element's column is simply `position`. If the table did have a position, the element would keep `position` and the column of section 9.3 would be `oe_position`. In the same way, an element named "Time" in an observation takes `time`, and the time of the event becomes `oe_time`.

Tables follow the same rules. The tables that this specification defines always keep their names: `ehr`, `composition` and `value_set_member` (sections 13.8, 14.4 and 12.4). Between two tables of the template, the first keeps the name and the other gets a number added, as in rule 3. So a template whose entry is named "Value set member" has the table `value_set_member_2`, and the table of value set members keeps its name in every contract, whether or not that contract uses it.

The rule compares whole column names, after they are cut to 63 bytes, so a clash can come from two different elements. Suppose Body weight also had an element "Weight units", a DV_TEXT, after "Weight". Its column would be `weight_units`, the same as the units column of "Weight". "Weight" comes first and keeps the name, so the new element's column becomes `weight_units_2`.

### 9.11 Activities of an instruction

An INSTRUCTION says what should be done, such as a medication order. The Reference Model gives it a list of ACTIVITY objects, each with a `description` that holds the elements of the archetype, and a few attributes of its own.

In a contract, an instruction has at most one activity. Each row of an instruction's table is one INSTRUCTION with its one ACTIVITY, as each row of an observation's table is one event (section 9.9). `INSTRUCTION.activities` and `ACTIVITY.description` are flattened, no prefix, so the elements of the activity are columns of the instruction's row, named after the elements, next to the elements of the protocol. In the medication order, "Medication item" in the activity's description is the column `medication_item` of the table `medication_order`. A cluster or an element that repeats inside the activity is a table below the instruction's table, as anywhere else (section 9.3).

Archetypes almost always define one activity, such as "Order" (`at0001`) in the medication order. A template that keeps more than one kind of activity cannot be compiled, because a row could not say which of them it holds: the contract template must keep one (section 5). When the template allows the activity more than once, the contract still holds one in each instruction, and a second activity is a second instruction. When the template makes the activity optional, its elements are optional too, and a row whose activity columns are all empty is an instruction without an activity.

The other attributes of the instruction and the activity are not columns:

| attribute | treatment | why |
|---|---|---|
| `INSTRUCTION.narrative` | from the template | The Reference Model requires a human-readable narrative. What the instruction says is already in the elements of its activity, and a narrative column would say it a second time, in free text that can disagree with them. The export writes the name of the instruction in the template, such as "Medication order". |
| `INSTRUCTION.expiry_time` | left out | A time that helps a workflow decide when an instruction has lapsed. It is not part of what the modeller defines. |
| `INSTRUCTION.wf_definition` | left out | An expression for a workflow engine. |
| `ACTIVITY.timing` | left out | A parsable string for machines, such as an ISO 8601 repetition. When an archetype models timing, it does so with elements that clinicians reviewed, such as the cluster `timing_daily` in the medication order, and those are columns. |
| `ACTIVITY.action_archetype_id` | from the template | The pattern of the ACTION archetypes that carry out the activity. The export writes the template's pattern, or `/.*/`, any ACTION, when the template has none. |

This follows section 3.3: the contract keeps what the modeller defined in the archetype, and leaves out the attributes that serve a workflow engine or repeat the elements. A template that requires `narrative`, `expiry_time`, `wf_definition` or `timing` cannot be compiled, because the export could not write a value that the template would accept.

### 9.12 Evaluations and admin entries

An EVALUATION, such as a problem or diagnosis, and an ADMIN_ENTRY, such as a triage or an admission, have no events and no activities. Each row of their table is one entry. `ENTRY.data` is flattened, no prefix, so the elements of the entry are columns of its row, named after the elements. In a template with the admin entry Triage (`openEHR-EHR-ADMIN_ENTRY.triage.v0`), the elements "Priority assignment", "Rationale" and "Disposition" are the columns `priority_assignment`, `rationale` and `disposition` of the table `triage`. A cluster or an element that repeats is a table below the entry's table, as anywhere else (section 9.3).

An EVALUATION is a CARE_ENTRY, so it also has a `protocol`, which is flattened, no prefix, into the same row. An ADMIN_ENTRY is not a CARE_ENTRY: it records an administrative fact, not care, and it has `data` only.

When the template allows the entry once in a composition (its occurrences are `0..1` or `1..1`), the table has a rule `<table>_once`: a composition has at most one row. When it allows more, each row is an entry of its own, and the export writes one EVALUATION or ADMIN_ENTRY for each row. The other attributes of the entry follow ENTRY and CARE_ENTRY in Appendix A.

This follows section 3.3: these entries hold nothing but the elements the modeller defined, so they need nothing but those columns.

### 9.13 Actions

An ACTION records something that was done, such as a procedure or a dose of a medication. Each row of an action's table is one ACTION. `ACTION.description` is flattened, no prefix, so the elements of the action are columns of its row, and so is the `protocol`, as for every CARE_ENTRY. In the procedure action (`openEHR-EHR-ACTION.procedure.v1`), "Procedure name" is the column `procedure_name` of the table `procedure`. A cluster or an element that repeats is a table below the action's table (section 9.3).

The action's own attributes:

| attribute | treatment | why |
|---|---|---|
| `ACTION.time` | column `time`, timestamp, required | When the action was done. It is required in the Reference Model, and no template fixes it. It is named `oe_time` when an element of the template has the name `time` (section 9.10). |
| `ACTION.ism_transition` | from the template | The step of the instruction state machine that the action reached. A row means the action was carried out, so the state is completed (below). |
| `ACTION.instruction_details` | left out | A reference to the INSTRUCTION that the action carries out, by the identifier the CDR gave the instruction's composition, and an expression for a workflow engine. A contract holds neither. |
| `ISM_TRANSITION.transition` | left out | The change between two states of the state machine, such as "start". It describes the workflow, not what was done. |
| `ISM_TRANSITION.reason` | left out | Free texts that say why the state changed. Archetypes that need a reason model it as an element of the description, which is a column. |

**The state of an action.** An archetype names the steps of its pathway, such as "Procedure planned", "Procedure cancelled" and "Procedure completed", and binds each step to one state of the instruction state machine: planned, cancelled, completed. In a contract, a row of an action means that the action was carried out. There is no column for its state or its step, and the export writes the state completed (`openehr` 532), with the template's careflow step whose state is completed:

- When the template has one completed step, such as "Procedure completed", the export writes that step.
- When it has more than one, such as "Medication course completed" and "Prescription fulfilled" in the medication action, a row cannot say which, so the export writes the state completed and no careflow step. A template that requires the careflow step cannot be compiled.
- When it keeps one step only, whatever its state, the template fixes it, and the export writes that step and its state. A template that keeps only "Dose administered" (active) records doses that were given.
- When it has steps and none of them is completed, and more than one step, the template cannot be compiled: a contract template must keep a completed step, or one step only (section 5).

The cost is that a contract cannot record an action that did not happen as planned: a cancelled procedure, a postponed appointment or a suspended medication. These are states of a workflow. A system that manages the workflow holds them, and a contract holds what was done. A template that keeps one step, such as a template for cancellations only, can still record that step. This follows section 3.3: the contract keeps the elements the modeller defined for the action, and leaves the state machine, which serves workflow engines, to the template. A template that requires `instruction_details`, or the `transition` or `reason` of its careflow step, cannot be compiled, because the export could not write a value that the template would accept.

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
| `<x>_code` | string | the code (`code_string`) |
| `<x>_terminology` | string | the terminology (`terminology_id`), such as `SNOMED-CT`, `LOINC`, `openehr` or `local`; for a code of a FHIR value set, the URI of its code system, such as `http://snomed.info/sct` (section 12.4) |

Both columns are set together. `terminology_version`, `uri` and `preferred_term` are left out.

A `Terminology_term` adds the text of the term, as `<x>_text`. In a data value, `DV_CODED_TEXT` carries the text in its own `value`, so its group is `<x>`, `<x>_code` and `<x>_terminology` (section 12).

### 10.3 Dates and times

| BASE type | ODCS `logicalType` | `logicalTypeOptions` |
|---|---|---|
| `Iso8601_date` | `date` | |
| `Iso8601_date_time` | `timestamp` | `timezone: true` |
| `Iso8601_time` | `time` | `timezone: true` |
| `Iso8601_duration` | `string` | `format: iso8601-duration` |
| `Iso8601_timezone` | `string` | `format: iso8601-timezone` |

openEHR allows partial dates and times, such as `2020` or `2020-05`, and times with no offset. A contract does not, unless the template forbids a complete value (below): a date MUST be a complete calendar date, and a date and time or a time MUST be complete and carry an offset. A producer MUST NOT complete a partial value with defaults of the engine or the session.

Partial values are rare in structured data, and no engine type holds them, so allowing them would make every date column text. That would fail the test that the tables work with the usual tools (section 3.3).

ODCS has no duration type. A duration is ISO 8601 text, such as `PT30M`.

A template can forbid part of a date or time with `XX` in its pattern, such as `yyyy-??-XX` for a date without a day. The modeller says that the value is known only to that precision: the year, and perhaps the month, in which a problem was first recognised. Such a value can never be complete, so it is the exception to the rule above. Its column is a `string`, with a `pattern` option that allows exactly the values of the template's pattern: a field in letters is required, `??` is optional and `XX` is not allowed. `yyyy-??-XX` becomes `^\d{4}(-\d{2})?$`, which allows `2019` and `2019-03`. A value with a time carries an offset, as every time of a contract does. The export writes the text as the value of the DV_DATE, DV_DATE_TIME or DV_TIME. This follows section 3.3: the template keeps the modeller's intent, and a complete date would claim a precision the data does not have.

A template can limit the fields of a duration with a pattern, such as `PYMWD` (years, months, weeks and days) or `PTS` (seconds only). The duration's column then has a `pattern` option that allows only those fields: `PYMWD` becomes `^-?P(\d+Y)?(\d+M)?(\d+W)?(\d+D)?$`. A CDR refuses a duration with a field the pattern does not allow, such as `PT1H` where the pattern is `PYMWD`.

### 10.4 Intervals

An [`Interval<T>`](https://specifications.openehr.org/releases/BASE/Release-1.2.0/foundation_types.html#_interval_class) merges its two bounds with the prefixes `lower` and `upper`: the columns of `T`, as `<x>_lower_…` and `<x>_upper_…`.

- Every bound is inclusive. `lower_included` and `upper_included` are always true.
- A null bound is unbounded. `lower_unbounded` is true when the lower columns are null, and the same for upper.
- Each bound is set whole: the columns of a bound are all set, or all null.
- What the template says of a bound, such as its units, its range or the pattern of a duration, applies to the bound's columns as it does to a value of that type (section 12).
- The lower bound is not greater than the upper bound. Quantities and counts compare their magnitudes, ordinals and scales their values, proportions their numerator divided by the denominator, and dates and times their values. Durations are not compared, because a duration is an ISO 8601 string, which plain SQL cannot order.
- The two bounds of a quantity have the same units. A unit could be converted to another, but that needs UCUM, which a rule in plain SQL does not have.

The type of the bounds comes from the template: from `DV_INTERVAL<T>`, or from the constraints on `lower` and `upper`. Some exports of a template write a bare `DV_INTERVAL`, without its parameter and without bounds, even where the archetype says `DV_INTERVAL<DV_DATE_TIME>`.

- **A value or an interval of it.** When the element allows the bare interval and exactly one other type, and that type is ordered (DV_QUANTITY, DV_COUNT, DV_PROPORTION, DV_ORDINAL, DV_SCALE, DV_DATE, DV_DATE_TIME, DV_TIME or DV_DURATION), the bounds have that type, and the constraints of that type apply to each bound. An archetype that offers a value or a range offers a range of the same value: a dose of 5 mg or of 5 to 10 mg, a specimen collected at one time or over a period. This follows section 3.3: the template keeps the modeller's intent, and the other type is the only sign of it that the template carries.
- **Otherwise** the compiler refuses the template (section 8.1), because nothing in the template says what the interval's columns would hold. The contract template can fix it by constraining one of the bounds.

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

An `OBJECT_REF.namespace` MUST match `[a-zA-Z][a-zA-Z0-9_:\/&?+-]*`. This is narrower than the pattern of BASE, `[a-zA-Z][a-zA-Z0-9_.:\/&?=+-]*`: it leaves out `.` and `=`, because CDRs in use refuse a namespace that holds them. Every conforming row set must export as a valid COMPOSITION (section 3.3), so the contract allows only what a CDR accepts, and every namespace it allows still matches the pattern of BASE.

## 12. Data types

The data types are defined in the [Data Types Information Model](https://specifications.openehr.org/releases/RM/Release-1.1.0/data_types.html). An ELEMENT whose value is a data value gives one group of columns, named after the element.

### 12.1 Column groups

| RM type | columns | logical types | rules |
|---|---|---|---|
| DV_BOOLEAN | `<x>` | boolean | |
| DV_TEXT | `<x>` | string | |
| DV_CODED_TEXT | `<x>`, `<x>_code`, `<x>_terminology`; or `<x>` alone for local codes (below) | string | all three set together; the code checked as one value (below) |
| DV_ORDINAL | `<x>`, `<x>_symbol`, `<x>_code`, `<x>_terminology`; or `<x>`, `<x>_symbol` for local codes (below) | integer, string | all set together; each value with its own symbol |
| DV_SCALE | as DV_ORDINAL | number, string | as DV_ORDINAL |
| DV_QUANTITY | `<x>_magnitude`, `<x>_units`; or `<x>` alone for one unit (below) | number, string | set together; units in UCUM |
| DV_COUNT | `<x>_magnitude` | integer (`i64`) | |
| DV_PROPORTION | `<x>_numerator`, `<x>_denominator`, and `<x>_type` when the template allows more than one type | number, number, integer | set together; denominator not zero; unitary: denominator 1; percent: denominator 100; fraction and integer fraction: whole numbers |
| DV_DATE | `<x>` | date | complete (10.3) |
| DV_DATE_TIME | `<x>` | timestamp | complete, with an offset (10.3) |
| DV_TIME | `<x>` | time | complete, with an offset (10.3) |
| DV_DURATION | `<x>` | string | ISO 8601 duration |
| DV_IDENTIFIER | `<x>_id`, `<x>_issuer`, `<x>_assigner`, `<x>_type` | string | `<x>_id` is set when any of the others is |
| DV_URI | `<x>` | string (`format: uri`) | |
| DV_EHR_URI | `<x>` | string (`format: uri`) | the scheme is `ehr` (pattern `^ehr:`) |
| DV_PARSABLE | `<x>`, `<x>_formalism` | string | set together |
| DV_MULTIMEDIA | `<x>_uri`, `<x>_media_type`, `<x>_size`, `<x>_alternate_text` | string, string, integer, string | uri, media type and size set together; the media type is one of the template's, when it lists them |
| DV_STATE | as DV_CODED_TEXT: `<x>`, `<x>_code`, `<x>_terminology`; or `<x>` alone for local codes | string | as DV_CODED_TEXT (section 12.5) |
| DV_INTERVAL&lt;T&gt; | the columns of T, as `<x>_lower_…` and `<x>_upper_…` | as T | section 10.4 |
| DV_GENERAL_TIME_SPECIFICATION, DV_PERIODIC_TIME_SPECIFICATION | `<x>`, `<x>_formalism` | string | set together |
| DV_PARAGRAPH | | | refused: deprecated in the Reference Model, which says to use DV_TEXT formatted as Markdown |

An element must allow at least one of these types. An element that allows any data type, and a type that the table does not list, are refused (section 8.1): the template has not said what the element holds, so no column can hold it. This follows section 3.3: the data type is part of the modeller's intent, and the contract does not guess it.

"Set together" means that the columns of the group are all null or all set. These are the attributes that the Reference Model makes mandatory in the type. A required element makes them all required.

**What the template fixes is not a column.** When the template allows only one value for an attribute of a data value, that value is part of the model, not of the data. The attribute has no column, and the export writes the value from the template. This follows section 3.3: the template keeps the modeller's intent, and a producer does not repeat a constant on every row. Three cases come up in practice:

- **A quantity with one unit.** When the template allows one unit, such as `mm[Hg]` for systolic pressure, the group is one column `<x>`, a number, with the element's name alone. The description of the column names the unit: "Systolic, in mm[Hg]: …". The range that the template gives for that unit is a rule on the column. When the template allows more than one unit, or any unit, the group is `<x>_magnitude` and `<x>_units`.
- **Local codes.** When a DV_CODED_TEXT is bound to a list of local codes of the archetype, its terminology is always `local`, and the template gives each code a text. The group is one column `<x>`, which holds the text of the code in the template's language, such as `Sitting`, and its valid values are those texts. The export finds the code from the text. Text is used rather than the code because it is what a data team reads and writes, and the column names are in the same language. If two codes of the list have the same text, the text cannot identify the code, and the group keeps its three columns.
- **Ordinals with local codes.** In the same way, a DV_ORDINAL or DV_SCALE whose symbols are all local codes is `<x>`, the number, and `<x>_symbol`, the text of the symbol. Two symbols can share a number, as in NEWS2, where both "≤8" and "≥25" score 3, so the number alone cannot stand for the symbol.

A change of the template that allows a second unit or a code of another terminology changes the columns. That is a change of the contract, as any change of the template is.

**A code is checked as one value.** A code means something only together with its terminology, and a local code also with its text. When a DV_CODED_TEXT keeps its three columns, a rule checks the three together: the pair (`<x>_terminology`, `<x>_code`) is one of the pairs that the template allows, and for a local code `<x>` is its text. A template can also give the text of an external code, as a term definition with the code `<terminology>::<code>`, such as `SNOMED-CT::1240741000000103`. Then `<x>` must be that text too, because a CDR checks it against the template. Two separate lists of valid values, one for the codes and one for the terminologies, would accept a code of one terminology with the name of another. The rule for an ordinal checks the number, the code, the terminology and the text in the same way. When the template binds a terminology but lists no codes, the rule checks the terminology only (section 15). When it binds a FHIR value set, the code is checked against the codes of that value set (section 12.4).

The attributes of a data value that have no column, such as `normal_range`, `accuracy` or `mappings`, are listed in Appendix A with their reasons.

### 12.2 Text and coded text

In the Reference Model, DV_CODED_TEXT is a subtype of DV_TEXT. So an element whose template allows DV_TEXT can hold a DV_CODED_TEXT as well, as any subtype can stand where its parent type is allowed. A contract does not follow this. It takes the type that the template names as the type of the data:

- An element whose template allows only DV_TEXT is text. Its group is the one column `<x>`, with no code and no terminology, and the export writes a DV_TEXT.
- An element whose template allows only DV_CODED_TEXT is coded. Its group is `<x>`, `<x>_code` and `<x>_terminology`, all set together, or `<x>` alone for local codes (section 12.1). Every row holds a code, and the code is checked (sections 12.1 and 12.4).

A contract says what a producer must write and what a consumer can rely on. If a text could also carry a code, every text element would need code columns that are empty in almost every row, and a consumer could not tell whether a column holds codes or not. The template already says which one the modeller meant, so the contract keeps it (section 3.3).

**Coded text with a fallback to text.** Some elements should be coded when a code is known, and text when it is not, such as a diagnosis that is coded in SNOMED CT where the producer has a code and written as text where it has not. A template says so by allowing both types for the element's value: a DV_CODED_TEXT, with its codes or value set, and a DV_TEXT, side by side as two alternatives of `ELEMENT.value`. This is the way ADL 1.4 has to say it, and archetype editors write it so when both types are chosen for an element. The element is then one coded group, `<x>`, `<x>_code` and `<x>_terminology`, with a looser rule: `<x>` can stand alone. A row with text and no code is a DV_TEXT. A row with a code is a DV_CODED_TEXT, and then all three columns are set, and the code is checked as for any coded text.

When the coded text is bound to local codes (section 12.1), the group is `<x>` alone, with no list of valid values. A row whose text is the text of one of the codes is a DV_CODED_TEXT with that code. Any other text is a DV_TEXT.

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

At most one group has values. When the element is required, exactly one group has values. An interval has a value when either of its bounds has one.

### 12.4 Codes from a FHIR value set

A template can bind a DV_CODED_TEXT to a value set that is kept outside the archetype. A binding is part of the modeller's intent, so the contract keeps it (section 3.3): a code in the column must be one of the codes of the value set. This specification supports one form of binding: a FHIR ValueSet, named by its canonical URL.

**The form of the binding.** A DV_CODED_TEXT is bound to a FHIR value set when its attribute `defining_code` has a `C_CODE_REFERENCE` whose `referenceSetUri` has this form:

```abnf
reference-set-uri = "terminology://fhir.hl7.org/ValueSet/$expand?url=" canonical
canonical         = 1*( %x21-24 / %x27-7E / pct-encoded )   ; visible ASCII except "%" and "&"
pct-encoded       = "%" HEXDIG HEXDIG
```

In the operational template (ADL 1.4) it looks like this:

```xml
<attributes xsi:type="C_SINGLE_ATTRIBUTE">
  <rm_attribute_name>defining_code</rm_attribute_name>
  <children xsi:type="C_CODE_REFERENCE">
    <rm_type_name>CODE_PHRASE</rm_type_name>
    <referenceSetUri>terminology://fhir.hl7.org/ValueSet/$expand?url=http://hl7.org/fhir/ValueSet/condition-severity</referenceSetUri>
  </children>
</attributes>
```

- The prefix MUST match exactly, character for character, in the same case. The text of `referenceSetUri` is taken as it is, with no white space removed.
- `canonical` is the value of the parameter `url`: everything after `url=`. It is read as a URI query is read (RFC 3986): each percent-encoded octet is decoded, once, and the octets are read as UTF-8. A `+` stays a `+`. The text that results is the canonical URL of the value set, and it is compared with `value_set` as a string. So `http%3A%2F%2Fhl7.org%2Ffhir%2FValueSet%2Fcondition-severity` and `http://hl7.org/fhir/ValueSet/condition-severity` name the same value set. A canonical URL that holds a character a URI cannot hold as it is, such as a space, `%` or `&`, writes it percent-encoded. The canonical URL must not be empty or only white space, and must not hold a control character.
- `canonical` is the whole identity of the value set, and a version is part of it. A template that needs one version names it in the canonical URL, in FHIR's form `<url>|<version>`, such as `http://hl7.org/fhir/ValueSet/condition-severity|4.0.1`; a modeller or a terminology server can also give each version a URL of its own. This specification gives a version no meaning of its own: `…/condition-severity` and `…/condition-severity|4.0.1` are two value sets, each with its own rows. A canonical URL without a version is the value set as the terminology server expands it when its codes are loaded.
- Nothing follows `canonical`: there is no `&` and no further parameter of `$expand`, such as `count` or `displayLanguage`. How a value set is expanded is the choice of whoever expands it (section 8.4), not of the template.
- `fhir.hl7.org` marks the value set as a FHIR ValueSet. It does not name the server that expands it. The terminology server is given to the operation of section 8.4.

This is the form in which openEHR templates already bind FHIR value sets, and which CDRs already read to validate codes against a FHIR terminology server. The openEHR specifications do not define it. This specification adopts it as it is, so that a template that already binds a FHIR value set needs no change for a contract (section 3.3).

A `referenceSetUri` that does not have this form is refused (section 8.1). That includes a further parameter, a different case, and other forms of URI, such as one that names a terminology by a local name. A value set that ECL defines is bound through its FHIR canonical URL, as an implicit value set of SNOMED CT, such as `http://snomed.info/sct?fhir_vs=ecl/<<272741003`. An expression with spaces writes them as `%20`:

```
terminology://fhir.hl7.org/ValueSet/$expand?url=http://snomed.info/sct?fhir_vs=ecl/<<%20404684003%20:%20363698007%20=%20<<%2039057004
```

binds the value set `http://snomed.info/sct?fhir_vs=ecl/<< 404684003 : 363698007 = << 39057004`. Reading the value of `url` as a URI is read lets a template bind any FHIR value set, with any expression the terminology server accepts, in the one form above. This follows section 3.3: a binding is the modeller's intent, and a contract that did not check it would drop that intent without a sign.

**The columns.** The group keeps its three columns, `<x>`, `<x>_code` and `<x>_terminology` (section 12.1). `<x>_terminology` holds the URI of the code system of the code, as the value set gives it, such as `http://snomed.info/sct`. It does not hold an openEHR name for the terminology, such as `SNOMED-CT`. The value set names its codes by that URI, so the two compare as they are, and the specification keeps no list that pairs openEHR names with URIs. `<x>_code` has the ODCS property `authoritativeDefinitions`, with `type: valueSet` and the canonical URL, so a tool can find which value set the column needs:

```yaml
- name: severity_code
  logicalType: string
  authoritativeDefinitions:
  - type: valueSet
    url: http://hl7.org/fhir/ValueSet/condition-severity
```

**The table of value set members.** The codes of every value set are in one table, `value_set_member`, with one row for each code of each value set. Its columns are the columns of the value set relation of SQL on FHIR ([Terminology in SQL](https://build.fhir.org/ig/HL7/sql-on-fhir/en/terminology-in-sql.html)) that a contract needs, and one more, `value_set`, that says which value set the row belongs to:

| column | logical type | required | holds |
|---|---|---|---|
| `value_set` | string | yes | the canonical URL of the value set, as the template gives it, with its version when it has one |
| `system` | string | yes | the code system of the code |
| `code` | string | yes | the code |
| `display` | string | no | the display of the code |

The rows of a value set are the entries of its expansion (`expansion.contains`), at any depth, except an entry marked `abstract`, which only groups other entries. A code that the expansion lists twice is one row. An inactive code is a code of the value set, as in SQL on FHIR. A code that the expansion lists under two versions of its code system is one row too. The relation of SQL on FHIR also has the columns `version` and `inactive`. The table leaves them out, because no rule reads them. A code in openEHR has no version of its code system, and which version of a value set the rows hold is decided by its canonical URL. An inactive code is a member like any other. `display` stays, because it is what a person reads to find a code.

There is one table for all value sets, not one table for each. In SQL on FHIR a value set is an input that one query names and binds. A place that holds data loads the codes once, for every contract that uses them. One table needs no name for each value set, so two value sets cannot collide by name: they are two URLs. It is one load and one set of rules, and a new value set needs no new table. This follows the second test of section 3.3: the table is an ordinary table that any tool can load and join. A SQL on FHIR runner can still use each value set as its relation, by selecting the rows of one `value_set`. A lookup in the table is as fast as in a table of its own when it is indexed, sorted or clustered on `value_set`.

The table is the same in every contract that has it, and one table serves every contract of the place that holds the data. Its name is always `value_set_member` (section 9.10). A contract has the table when it binds at least one FHIR value set.

**Rules.** Each group that is bound to a value set has a rule `<x>_value_set`: a code in `<x>_code` is a code of the value set, with its code system.

```yaml
- id: severity_value_set
  type: sql
  query: |
    SELECT COUNT(*) FROM {object} AS r
    WHERE r.severity_code IS NOT NULL
      AND NOT EXISTS (SELECT 1 FROM value_set_member AS m
                      WHERE m.value_set = 'http://hl7.org/fhir/ValueSet/condition-severity'
                        AND m.system = r.severity_terminology
                        AND m.code = r.severity_code)
  mustBe: 0
```

The table `value_set_member` has two rules of its own:

- `value_set_member_key`: a value set has each code of a code system once.
- `value_set_member_loaded`: every value set of the contract has rows. Once the codes are pinned (below), every value set has exactly the number of distinct (`system`, `code`) pairs of its expansion.

**Pinned codes.** The table `value_set_member` is in the place that holds the data, and the producer can write to it. A producer that loads only part of a value set, another version of it, or adds a code of its own, would then pass every rule against codes the contract never allowed. So the contract pins the number of codes of each value set it binds, when they are expanded (section 8.4). The number goes into the rule `value_set_member_loaded`, which then compares it with the number of distinct (`system`, `code`) pairs of each value set in the table:

```yaml
- id: value_set_member_loaded
  type: sql
  query: |
    SELECT COUNT(*) FROM (
      SELECT 'http://hl7.org/fhir/ValueSet/condition-severity' AS value_set, 3 AS codes
    ) AS needed
    LEFT JOIN (SELECT value_set, COUNT(*) AS codes
               FROM (SELECT DISTINCT value_set, system, code FROM {object}) AS d
               GROUP BY value_set) AS found
      ON found.value_set = needed.value_set
    WHERE found.codes IS NULL OR found.codes <> needed.codes
  mustBe: 0
```

The pin is a number and not a list of the codes or a hash of them, so that it stays a rule in plain SQL. Any tool that runs the rules of the contract checks it, on any engine (section 15). A list would make a contract as large as its value sets, and the hash functions, the functions that join strings and the order in which strings sort differ from engine to engine. A number catches the mistakes that happen in practice: a value set that was not loaded, or only in part, another version of it, and a code added to it. It does not catch a code replaced by another, which a mistake rarely does. A pin protects the contract from mistakes, not from a producer who wants to deceive it: whoever controls the data system controls the data too. This follows section 3.3: the value set is part of what the modeller bound, so the contract keeps it by more than its name, and the second test, because the check is an ordinary rule.

**Where the codes come from.** The compiler does not expand the value sets, so compiling stays a pure function of the template (section 8.1). The producer loads the codes into `value_set_member`. An implementation can expand them from a FHIR terminology server, and can load them, for it (section 8.4). When the codes are not loaded, the test fails like any other: the table is missing, so every rule that reads it fails, or a value set has no rows or another number of codes, so `value_set_member_loaded` fails. The test needs no step of its own before the rules, so a contract is tested in full by any tool that runs its rules (section 8.2). An implementation SHOULD say, when `value_set_member_loaded` fails, that the failures of the rules of the value sets may come from codes that were not loaded, and not from the data.


### 12.5 States

A DV_STATE is a state in a state machine that an archetype defines, such as the stage of a process. It holds a coded text, `value`, and `is_terminal`, which says whether the state ends the machine.

The columns of a DV_STATE are the columns of its coded text, with the same rules (sections 12.1 and 12.4). The states almost always come from the archetype's own local codes, so the group is usually `<x>` alone, holding the text of the state, with the texts of the template as its valid values, like any list of local codes.

`is_terminal` is not a column. Whether a state ends the machine belongs to the state, not to each row that is in it, so it is part of the model. The export writes the value the template fixes for it, and false when the template does not fix it. This follows section 3.3: a value that the template fixes is never a column.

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
| `archetype_details` (LOCATABLE) | 0..1 | ARCHETYPED | constant | `archetype_id` `openEHR-EHR-EHR_STATUS.generic.v1` and `rm_version` `1.1.0`. An EHR_STATUS is an archetype root, and the RM requires `archetype_details` on every archetype root (the invariant `Archetyped_valid` of LOCATABLE). |
| `links`, `feeder_audit` (LOCATABLE) | 0..*, 0..1 | | left out | Links and feeder audit are left out everywhere ([Appendix A](#appendix-a-every-class-and-attribute)). |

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
- `subject_namespace` MUST match `[a-zA-Z][a-zA-Z0-9_:\/&?+-]*`, the namespace pattern of OBJECT_REF (section 11).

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
    description: The EHR object is the root object and access point of an EHR for a subject of care.
    properties:
    - name: ehr_id
      logicalType: string
      description: The unique identifier of this EHR.
      required: true
      primaryKey: true
      primaryKeyPosition: 1
      unique: true
    - name: subject_id
      logicalType: string
      description: The subject of this EHR. The external_ref attribute can be used to contain a direct reference to the subject
        in a demographic or identity service. Alternatively, the association between patients and their records may be done
        elsewhere for security reasons. Globally unique id of an object, regardless of where it is stored.
      required: true
    - name: subject_namespace
      logicalType: string
      logicalTypeOptions:
        pattern: ^[a-zA-Z][a-zA-Z0-9_:\/&?+-]*$
      description: The subject of this EHR. The external_ref attribute can be used to contain a direct reference to the subject
        in a demographic or identity service. Alternatively, the association between patients and their records may be done
        elsewhere for security reasons. Namespace to which this identifier belongs in the local system context (and possibly
        in any other openEHR compliant environment) e.g. terminology , demographic . These names are not yet standardised.
      required: true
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
    description: <the description of the template's root archetype>
    properties:
    - name: id
      logicalType: string
      description: The key of the row (openEHR on SQL, section 9.5). The CDR gives the composition its own uid.
      required: true
      primaryKey: true
      primaryKeyPosition: 1
      unique: true
    - name: ehr_id
      logicalType: string
      description: Reference to object to which this version container belongs, e.g. the id of the containing EHR or other relevant
        owning entity.
      required: true
      relationships:
      - type: foreignKey
        to: ehr.ehr_id
    - name: start_time
      logicalType: timestamp
      logicalTypeOptions:
        timezone: true
      description: Start time of the clinical session or other kind of event during which a provider performs a service of any
        kind for the patient.
      required: true
    - name: end_time
      logicalType: timestamp
      logicalTypeOptions:
        timezone: true
      description: Optional end time of the clinical session.
      required: false
    - name: composer_name
      logicalType: string
      description: The person primarily responsible for the content of the Composition (but not necessarily its committal into
        the EHR system). This is the identifier which should appear on the screen. It may or may not be the person who entered
        the data. When it is the patient, the special self instance of PARTY_PROXY will be used. Optional human-readable name
        (in String form).
      required: true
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
| allowed values of one column: the texts of local codes, units, the numbers of an ordinal, event names | the template: a list of local codes, the units of a quantity, the values of an ordinal, the events of an observation | a `quality` rule with `metric: invalidValues`, `arguments.validValues` and `mustBe: 0` |
| a code is one that the template allows, with its terminology, and its text when the template gives one | the template: a list of codes in a terminology, the symbols of an ordinal | a `quality` rule with `type: sql` (section 12.1) |
| a code is a code of a FHIR value set, with its code system | the template: a `C_CODE_REFERENCE` to a FHIR value set | a `quality` rule with `type: sql` that reads the table `value_set_member` (section 12.4) |
| a pattern | the template: a string pattern; the RM: the namespace pattern | `logicalTypeOptions.pattern` |
| a range | the template: the range of an integer, a real, a count or a date | `logicalTypeOptions.minimum` and `maximum` |
| a rule that reads more than one column | the RM: columns set together, a denominator that is not zero, the bounds of an interval, at most one group of a choice; the template: a range for each unit of a quantity, an element that is required inside an optional cluster, the width of the interval events that leave it open | a `quality` rule with `type: sql`, a query that counts the rows that break it, and `mustBe: 0` |

A value set that the template lists as codes becomes a rule over the code, its terminology and, for a local code, its text, checked as one value (section 12.1). Local codes held by their text are one column, so their rule is a list of allowed values. A binding to a FHIR value set is checked against the codes of the value set in the table `value_set_member` (section 12.4). A binding of any other form is refused (section 8.1).

A rule that reads more than one column is written in a portable subset of SQL: comparison, `between`, `in`, `is null`, `and`, `or`, `not`, `case`, `count`, `count(distinct …)` and `floor`, a subquery in `from` with `group by` and `having` for a rule over the rows of one parent, and `exists`, `union all`, `distinct` and `left join` for the rules of section 12.4. It names its table as `{object}`, which it may give an alias. Only the rules of section 12.4 name another table, `value_set_member`. For example, the columns of a quantity are set together:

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
  "archetype_details": {
    "archetype_id": { "value": "openEHR-EHR-EHR_STATUS.generic.v1" },
    "rm_version": "1.1.0"
  },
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

The category and the setting are the template's constraints when it has them; the values above are the defaults. A date and time is written as ISO 8601 in UTC, such as `2026-03-01T08:00:00+00:00`. A timestamp column keeps the instant, but most engines do not keep the offset it was written with, so UTC is the one form that every data source gives the same way.

How the content and `other_context` are built from their tables is covered in later sections. Wherever the template fixes a value that has no column, the export writes it from the template: the unit of a quantity with one unit, the code and terminology of a local code from its text (section 12.1), the math function and a fixed width of an interval event, and the generic event of a row whose `event_type` is empty (section 9.9).

## Appendix A. Every class and attribute

This appendix is generated from the BMM files of RM 1.1.0 and BASE 1.2.0 (`sources/openehr-bmm/`) and from the decisions in [`rm-decisions.yaml`](rm-decisions.yaml). Edit the decisions, not this appendix, and run `uv run scripts/rm_appendix.py`. The script fails if an attribute of a listed class has no decision.

For each class: the first paragraph of its description in the Reference Model, then every attribute, its own first and then the inherited ones, with the class it comes from.

<!-- BEGIN GENERATED APPENDIX: uv run scripts/rm_appendix.py -->

### Foundation types

#### Terminology_code

> Primitive type representing a standalone reference to a terminology concept, in the form of a terminology identifier, optional version, and a code or code string from the terminology.

| attribute | from | occurrences | type | treatment | columns | reason |
|---|---|---|---|---|---|---|
| `terminology_id` |  | 1..1 | `String` | stored | `<x>_terminology` | The terminology that the code comes from. |
| `terminology_version` |  | 0..1 | `String` | left out |  | The template names the terminology. A version per value is rarely known by a producer. |
| `code_string` |  | 1..1 | `String` | stored | `<x>_code` | The code. |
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
| `value` |  | 1..1 | `DV_CODED_TEXT` | flattened | `<x>, <x>_code, <x>_terminology; or <x> alone for local codes` | The coded text of the state, with the columns and the rules of any coded text. The attribute value adds no name part (section 12.5). |
| `is_terminal` |  | 1..1 | `Boolean` | from the template |  | The value the template fixes, else false. Whether a state ends the state machine is part of the model, not of each row (section 12.5). |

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
| `defining_code` |  | 1..1 | `CODE_PHRASE` | flattened, no prefix | `<x>_code, <x>_terminology` | The code merges into the coded text without a prefix, so the group is <x>, <x>_code and <x>_terminology. When the template binds local codes, the code and the terminology come from the template and <x> holds the text of the code (section 12.1). |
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
| `terminology_id` |  | 1..1 | `TERMINOLOGY_ID` | flattened | `<x>_terminology` | A TERMINOLOGY_ID is one string, named terminology as in the FLAT format (section 9.2). For a code of a FHIR value set, it is the URI of the code system (section 12.4). |
| `code_string` |  | 1..1 | `String` | stored | `<x>_code` | The code. |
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
| `items` |  | 1..* | `List<DV_TEXT>` | left out |  | Deprecated in the Reference Model, which says to use a DV_TEXT formatted as Markdown instead. A template that uses it is refused (section 8.1). |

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
| `magnitude_status` |  | 0..1 | `String` | left out |  | A template does not constrain it, so a column would not follow the modeller's intent (section 3.3). A modeller who needs a comparator, such as <5, models it as an element of the archetype or template. |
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
| `magnitude_status` | DV_QUANTIFIED | 0..1 | `String` | left out |  | A template does not constrain it, so a column would not follow the modeller's intent (section 3.3). A modeller who needs a comparator, such as <5, models it as an element of the archetype or template. |
| `normal_status` | DV_ORDERED | 0..1 | `CODE_PHRASE` | left out |  | Interpretation of a value. A consumer can derive it from reference ranges. |
| `normal_range` | DV_ORDERED | 0..1 | `DV_INTERVAL` | left out |  | A range for each value would double the columns. Templates give ranges as constraints. |
| `other_reference_ranges` | DV_ORDERED | 0..* | `List<REFERENCE_RANGE<DV_ORDERED>>` | left out |  | A list would need its own table. |

#### DV_ABSOLUTE_QUANTITY (abstract)

> Abstract class defining the concept of quantified entities whose values are absolute with respect to an origin. Dates and Times are the main example.

Inherits from `DV_QUANTIFIED`.

| attribute | from | occurrences | type | treatment | columns | reason |
|---|---|---|---|---|---|---|
| `accuracy` |  | 0..1 | `DV_AMOUNT` | left out |  | Accuracy is left out. |
| `magnitude_status` | DV_QUANTIFIED | 0..1 | `String` | left out |  | A template does not constrain it, so a column would not follow the modeller's intent (section 3.3). A modeller who needs a comparator, such as <5, models it as an element of the archetype or template. |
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
| `units` |  | 1..1 | `String` | stored | `<x>_units` | The units, in UCUM. When the template allows one unit, it comes from the template, and the magnitude is the column <x> (section 12.1). |
| `normal_range` |  | 0..1 | `DV_INTERVAL<DV_QUANTITY>` | left out |  | See DV_ORDERED. |
| `other_reference_ranges` |  | 0..* | `List<REFERENCE_RANGE<DV_QUANTITY>>` | left out |  | See DV_ORDERED. |
| `units_system` |  | 0..1 | `String` | left out |  | Units are UCUM. |
| `units_display_name` |  | 0..1 | `String` | left out |  | Display text. |
| `accuracy_is_percent` | DV_AMOUNT | 0..1 | `Boolean` | left out |  | Accuracy is left out. |
| `accuracy` | DV_AMOUNT | 0..1 | `Real` | left out |  | Accuracy is left out. |
| `magnitude_status` | DV_QUANTIFIED | 0..1 | `String` | left out |  | A template does not constrain it, so a column would not follow the modeller's intent (section 3.3). A modeller who needs a comparator, such as <5, models it as an element of the archetype or template. |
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
| `magnitude_status` | DV_QUANTIFIED | 0..1 | `String` | left out |  | A template does not constrain it, so a column would not follow the modeller's intent (section 3.3). A modeller who needs a comparator, such as <5, models it as an element of the archetype or template. |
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
| `magnitude_status` | DV_QUANTIFIED | 0..1 | `String` | left out |  | A template does not constrain it, so a column would not follow the modeller's intent (section 3.3). A modeller who needs a comparator, such as <5, models it as an element of the archetype or template. |
| `normal_status` | DV_ORDERED | 0..1 | `CODE_PHRASE` | left out |  | Interpretation of a value. A consumer can derive it from reference ranges. |

#### DV_ORDINAL

> A data type that represents integral score values, e.g. pain, Apgar values, etc, where there is:

Inherits from `DV_ORDERED`.

| attribute | from | occurrences | type | treatment | columns | reason |
|---|---|---|---|---|---|---|
| `symbol` |  | 1..1 | `DV_CODED_TEXT` | flattened | `<x>_symbol, <x>_code, <x>_terminology` | The coded text of the ordinal. When its codes are local, <x>_symbol holds the text and the code comes from the template (section 12.1). |
| `value` |  | 1..1 | `Integer` | stored | `<x>` | The ordinal number. The attribute value adds no name part. |
| `normal_status` | DV_ORDERED | 0..1 | `CODE_PHRASE` | left out |  | Interpretation of a value. A consumer can derive it from reference ranges. |
| `normal_range` | DV_ORDERED | 0..1 | `DV_INTERVAL` | left out |  | A range for each value would double the columns. Templates give ranges as constraints. |
| `other_reference_ranges` | DV_ORDERED | 0..* | `List<REFERENCE_RANGE<DV_ORDERED>>` | left out |  | A list would need its own table. |

#### DV_SCALE

> A data type that represents scale values, where there is:

Inherits from `DV_ORDERED`.

| attribute | from | occurrences | type | treatment | columns | reason |
|---|---|---|---|---|---|---|
| `symbol` |  | 1..1 | `DV_CODED_TEXT` | flattened | `<x>_symbol, <x>_code, <x>_terminology` | The coded text of the scale value. When its codes are local, <x>_symbol holds the text and the code comes from the template (section 12.1). |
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
| `magnitude_status` | DV_QUANTIFIED | 0..1 | `String` | left out |  | A template does not constrain it, so a column would not follow the modeller's intent (section 3.3). A modeller who needs a comparator, such as <5, models it as an element of the archetype or template. |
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
| `magnitude_status` | DV_QUANTIFIED | 0..1 | `String` | left out |  | A template does not constrain it, so a column would not follow the modeller's intent (section 3.3). A modeller who needs a comparator, such as <5, models it as an element of the archetype or template. |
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
| `magnitude_status` | DV_QUANTIFIED | 0..1 | `String` | left out |  | A template does not constrain it, so a column would not follow the modeller's intent (section 3.3). A modeller who needs a comparator, such as <5, models it as an element of the archetype or template. |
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
| `magnitude_status` | DV_QUANTIFIED | 0..1 | `String` | left out |  | A template does not constrain it, so a column would not follow the modeller's intent (section 3.3). A modeller who needs a comparator, such as <5, models it as an element of the archetype or template. |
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
| `magnitude_status` | DV_QUANTIFIED | 0..1 | `String` | left out |  | A template does not constrain it, so a column would not follow the modeller's intent (section 3.3). A modeller who needs a comparator, such as <5, models it as an element of the archetype or template. |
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
| `media_type` |  | 1..1 | `CODE_PHRASE` | flattened | `<x>_media_type` | The media type. The terminology is always IANA_media-types, so it has no column. |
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
| `name` |  | 1..1 | `DV_TEXT` | from the template |  | The name of the template node. A name the template codes is a DV_CODED_TEXT; when it is a choice of codes, the row holds it in `<x>_name` (section 9.7). |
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
| `archetype_details` | LOCATABLE | 0..1 | `ARCHETYPED` | constant |  | archetype_id openEHR-EHR-EHR_STATUS.generic.v1 and rm_version 1.1.0. An EHR_STATUS is an archetype root, and the RM requires archetype_details on every archetype root (LOCATABLE invariant Archetyped_valid). |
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
| `name` | LOCATABLE | 1..1 | `DV_TEXT` | from the template |  | The name of the template node. A name the template codes is a DV_CODED_TEXT; when it is a choice of codes, the row holds it in `<x>_name` (section 9.7). |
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

### Entries

#### ENTRY (abstract)

> The abstract parent of all `ENTRY` subtypes. An `ENTRY` is the root of a logical item of hard clinical information created in the clinical statement context, within a clinical session. There can be numerous such contexts in a clinical session. Observations and other Entry types only ever document information captured/created in the event documented by the enclosing Composition.

Inherits from `CONTENT_ITEM`.

| attribute | from | occurrences | type | treatment | columns | reason |
|---|---|---|---|---|---|---|
| `language` |  | 1..1 | `CODE_PHRASE` | export setting |  | The language of the composition (COMPOSITION.language). |
| `encoding` |  | 1..1 | `CODE_PHRASE` | constant |  | UTF-8 (IANA_character-sets). |
| `other_participations` |  | 0..* | `List<PARTICIPATION>` | left out |  | Participations are left out (EVENT_CONTEXT). |
| `workflow_id` |  | 0..1 | `OBJECT_REF` | left out |  | A reference into a workflow engine, which a contract does not hold. |
| `subject` |  | 1..1 | `PARTY_PROXY` | constant |  | PARTY_SELF: the subject of the EHR. A contract records data about its subject only. |
| `provider` |  | 0..1 | `PARTY_PROXY` | left out |  | A party that templates rarely constrain. |
| `name` | LOCATABLE | 1..1 | `DV_TEXT` | from the template |  | The name of the template node. A name the template codes is a DV_CODED_TEXT; when it is a choice of codes, the row holds it in `<x>_name` (section 9.7). |
| `archetype_node_id` | LOCATABLE | 1..1 | `String` | from the template |  | The node id, or the archetype id at an archetype root. |
| `uid` | LOCATABLE | 0..1 | `UID_BASED_ID` | assigned on commit |  | The CDR gives identifiers to the objects it stores. |
| `links` | LOCATABLE | 0..* | `List<LINK>` | left out |  | A link points at another object by its URI in the CDR, which the contract does not hold. |
| `archetype_details` | LOCATABLE | 0..1 | `ARCHETYPED` | from the template |  | The archetype id, the template id and the RM version. |
| `feeder_audit` | LOCATABLE | 0..1 | `FEEDER_AUDIT` | left out |  | The export does not record the feeder system yet (section 3.2). |

#### CARE_ENTRY (abstract)

> The abstract parent of all clinical `ENTRY` subtypes. A `CARE_ENTRY` defines protocol and guideline attributes for all clinical Entry subtypes.

Inherits from `ENTRY`.

| attribute | from | occurrences | type | treatment | columns | reason |
|---|---|---|---|---|---|---|
| `protocol` |  | 0..1 | `ITEM_STRUCTURE` | flattened | `the columns of its elements` | The elements that the template defines merge into the entry's row (section 9.2). |
| `guideline_id` |  | 0..1 | `OBJECT_REF` | left out |  | A reference to a guideline, which a template does not constrain. |
| `language` | ENTRY | 1..1 | `CODE_PHRASE` | export setting |  | The language of the composition (COMPOSITION.language). |
| `encoding` | ENTRY | 1..1 | `CODE_PHRASE` | constant |  | UTF-8 (IANA_character-sets). |
| `other_participations` | ENTRY | 0..* | `List<PARTICIPATION>` | left out |  | Participations are left out (EVENT_CONTEXT). |
| `workflow_id` | ENTRY | 0..1 | `OBJECT_REF` | left out |  | A reference into a workflow engine, which a contract does not hold. |
| `subject` | ENTRY | 1..1 | `PARTY_PROXY` | constant |  | PARTY_SELF: the subject of the EHR. A contract records data about its subject only. |
| `provider` | ENTRY | 0..1 | `PARTY_PROXY` | left out |  | A party that templates rarely constrain. |
| `name` | LOCATABLE | 1..1 | `DV_TEXT` | from the template |  | The name of the template node. A name the template codes is a DV_CODED_TEXT; when it is a choice of codes, the row holds it in `<x>_name` (section 9.7). |
| `archetype_node_id` | LOCATABLE | 1..1 | `String` | from the template |  | The node id, or the archetype id at an archetype root. |
| `uid` | LOCATABLE | 0..1 | `UID_BASED_ID` | assigned on commit |  | The CDR gives identifiers to the objects it stores. |
| `links` | LOCATABLE | 0..* | `List<LINK>` | left out |  | A link points at another object by its URI in the CDR, which the contract does not hold. |
| `archetype_details` | LOCATABLE | 0..1 | `ARCHETYPED` | from the template |  | The archetype id, the template id and the RM version. |
| `feeder_audit` | LOCATABLE | 0..1 | `FEEDER_AUDIT` | left out |  | The export does not record the feeder system yet (section 3.2). |

#### OBSERVATION

> Entry subtype for all clinical data in the past or present, i.e. which (by the time it is recorded) has already occurred. `OBSERVATION` data is expressed using the class `HISTORY<T>`, which guarantees that it is situated in time. `OBSERVATION` is used for all notionally objective (i.e. measured in some way) observations of phenomena, and patient-reported phenomena, e.g. pain.

Inherits from `CARE_ENTRY`.

| attribute | from | occurrences | type | treatment | columns | reason |
|---|---|---|---|---|---|---|
| `data` |  | 1..1 | `HISTORY<ITEM_STRUCTURE>` | flattened, no prefix | `the columns of its events` | Each row is one event of the history (section 9.9). |
| `state` |  | 0..1 | `HISTORY<ITEM_STRUCTURE>` | left out |  | A second history of the subject's state, with events of its own. Archetypes record state on each event instead (EVENT.state, section 9.9): none of the observation archetypes of CKM defines this history. |
| `protocol` | CARE_ENTRY | 0..1 | `ITEM_STRUCTURE` | flattened | `the columns of its elements` | The elements that the template defines merge into the entry's row (section 9.2). |
| `guideline_id` | CARE_ENTRY | 0..1 | `OBJECT_REF` | left out |  | A reference to a guideline, which a template does not constrain. |
| `language` | ENTRY | 1..1 | `CODE_PHRASE` | export setting |  | The language of the composition (COMPOSITION.language). |
| `encoding` | ENTRY | 1..1 | `CODE_PHRASE` | constant |  | UTF-8 (IANA_character-sets). |
| `other_participations` | ENTRY | 0..* | `List<PARTICIPATION>` | left out |  | Participations are left out (EVENT_CONTEXT). |
| `workflow_id` | ENTRY | 0..1 | `OBJECT_REF` | left out |  | A reference into a workflow engine, which a contract does not hold. |
| `subject` | ENTRY | 1..1 | `PARTY_PROXY` | constant |  | PARTY_SELF: the subject of the EHR. A contract records data about its subject only. |
| `provider` | ENTRY | 0..1 | `PARTY_PROXY` | left out |  | A party that templates rarely constrain. |
| `name` | LOCATABLE | 1..1 | `DV_TEXT` | from the template |  | The name of the template node. A name the template codes is a DV_CODED_TEXT; when it is a choice of codes, the row holds it in `<x>_name` (section 9.7). |
| `archetype_node_id` | LOCATABLE | 1..1 | `String` | from the template |  | The node id, or the archetype id at an archetype root. |
| `uid` | LOCATABLE | 0..1 | `UID_BASED_ID` | assigned on commit |  | The CDR gives identifiers to the objects it stores. |
| `links` | LOCATABLE | 0..* | `List<LINK>` | left out |  | A link points at another object by its URI in the CDR, which the contract does not hold. |
| `archetype_details` | LOCATABLE | 0..1 | `ARCHETYPED` | from the template |  | The archetype id, the template id and the RM version. |
| `feeder_audit` | LOCATABLE | 0..1 | `FEEDER_AUDIT` | left out |  | The export does not record the feeder system yet (section 3.2). |

#### EVALUATION

> Entry type for evaluation statements. Used for all kinds of statements which evaluate other information, such as interpretations of observations, diagnoses, differential diagnoses, hypotheses, risk assessments, goals and plans.

Inherits from `CARE_ENTRY`.

| attribute | from | occurrences | type | treatment | columns | reason |
|---|---|---|---|---|---|---|
| `data` |  | 1..1 | `ITEM_STRUCTURE` | flattened, no prefix | `the columns of its elements` | The elements that the template defines merge into the entry's row. Each row is one evaluation (section 9.12). |
| `protocol` | CARE_ENTRY | 0..1 | `ITEM_STRUCTURE` | flattened | `the columns of its elements` | The elements that the template defines merge into the entry's row (section 9.2). |
| `guideline_id` | CARE_ENTRY | 0..1 | `OBJECT_REF` | left out |  | A reference to a guideline, which a template does not constrain. |
| `language` | ENTRY | 1..1 | `CODE_PHRASE` | export setting |  | The language of the composition (COMPOSITION.language). |
| `encoding` | ENTRY | 1..1 | `CODE_PHRASE` | constant |  | UTF-8 (IANA_character-sets). |
| `other_participations` | ENTRY | 0..* | `List<PARTICIPATION>` | left out |  | Participations are left out (EVENT_CONTEXT). |
| `workflow_id` | ENTRY | 0..1 | `OBJECT_REF` | left out |  | A reference into a workflow engine, which a contract does not hold. |
| `subject` | ENTRY | 1..1 | `PARTY_PROXY` | constant |  | PARTY_SELF: the subject of the EHR. A contract records data about its subject only. |
| `provider` | ENTRY | 0..1 | `PARTY_PROXY` | left out |  | A party that templates rarely constrain. |
| `name` | LOCATABLE | 1..1 | `DV_TEXT` | from the template |  | The name of the template node. A name the template codes is a DV_CODED_TEXT; when it is a choice of codes, the row holds it in `<x>_name` (section 9.7). |
| `archetype_node_id` | LOCATABLE | 1..1 | `String` | from the template |  | The node id, or the archetype id at an archetype root. |
| `uid` | LOCATABLE | 0..1 | `UID_BASED_ID` | assigned on commit |  | The CDR gives identifiers to the objects it stores. |
| `links` | LOCATABLE | 0..* | `List<LINK>` | left out |  | A link points at another object by its URI in the CDR, which the contract does not hold. |
| `archetype_details` | LOCATABLE | 0..1 | `ARCHETYPED` | from the template |  | The archetype id, the template id and the RM version. |
| `feeder_audit` | LOCATABLE | 0..1 | `FEEDER_AUDIT` | left out |  | The export does not record the feeder system yet (section 3.2). |

#### ADMIN_ENTRY

> Entry subtype for administrative information, i.e. information about setting up the clinical process, but not itself clinically relevant. Archetypes will define contained information.

Inherits from `ENTRY`.

| attribute | from | occurrences | type | treatment | columns | reason |
|---|---|---|---|---|---|---|
| `data` |  | 1..1 | `ITEM_STRUCTURE` | flattened, no prefix | `the columns of its elements` | The elements that the template defines merge into the entry's row. Each row is one admin entry (section 9.12). |
| `language` | ENTRY | 1..1 | `CODE_PHRASE` | export setting |  | The language of the composition (COMPOSITION.language). |
| `encoding` | ENTRY | 1..1 | `CODE_PHRASE` | constant |  | UTF-8 (IANA_character-sets). |
| `other_participations` | ENTRY | 0..* | `List<PARTICIPATION>` | left out |  | Participations are left out (EVENT_CONTEXT). |
| `workflow_id` | ENTRY | 0..1 | `OBJECT_REF` | left out |  | A reference into a workflow engine, which a contract does not hold. |
| `subject` | ENTRY | 1..1 | `PARTY_PROXY` | constant |  | PARTY_SELF: the subject of the EHR. A contract records data about its subject only. |
| `provider` | ENTRY | 0..1 | `PARTY_PROXY` | left out |  | A party that templates rarely constrain. |
| `name` | LOCATABLE | 1..1 | `DV_TEXT` | from the template |  | The name of the template node. A name the template codes is a DV_CODED_TEXT; when it is a choice of codes, the row holds it in `<x>_name` (section 9.7). |
| `archetype_node_id` | LOCATABLE | 1..1 | `String` | from the template |  | The node id, or the archetype id at an archetype root. |
| `uid` | LOCATABLE | 0..1 | `UID_BASED_ID` | assigned on commit |  | The CDR gives identifiers to the objects it stores. |
| `links` | LOCATABLE | 0..* | `List<LINK>` | left out |  | A link points at another object by its URI in the CDR, which the contract does not hold. |
| `archetype_details` | LOCATABLE | 0..1 | `ARCHETYPED` | from the template |  | The archetype id, the template id and the RM version. |
| `feeder_audit` | LOCATABLE | 0..1 | `FEEDER_AUDIT` | left out |  | The export does not record the feeder system yet (section 3.2). |

#### ACTION

> Used to record a clinical action that has been performed, which may have been ad hoc, or due to the execution of an Activity in an Instruction workflow. Every Action corresponds to a careflow step of some kind or another.

Inherits from `CARE_ENTRY`.

| attribute | from | occurrences | type | treatment | columns | reason |
|---|---|---|---|---|---|---|
| `time` |  | 1..1 | `DV_DATE_TIME` | stored | `time` | When the action was done (section 9.13). |
| `ism_transition` |  | 1..1 | `ISM_TRANSITION` | from the template |  | A row means the action was carried out: the state completed, with the template's completed careflow step, or the one step the template keeps (section 9.13). |
| `instruction_details` |  | 0..1 | `INSTRUCTION_DETAILS` | left out |  | A reference to an instruction by the identifier the CDR gave its composition, which a contract does not hold (section 9.13). |
| `description` |  | 1..1 | `ITEM_STRUCTURE` | flattened, no prefix | `the columns of its elements` | The elements that the template defines merge into the action's row (section 9.13). |
| `protocol` | CARE_ENTRY | 0..1 | `ITEM_STRUCTURE` | flattened | `the columns of its elements` | The elements that the template defines merge into the entry's row (section 9.2). |
| `guideline_id` | CARE_ENTRY | 0..1 | `OBJECT_REF` | left out |  | A reference to a guideline, which a template does not constrain. |
| `language` | ENTRY | 1..1 | `CODE_PHRASE` | export setting |  | The language of the composition (COMPOSITION.language). |
| `encoding` | ENTRY | 1..1 | `CODE_PHRASE` | constant |  | UTF-8 (IANA_character-sets). |
| `other_participations` | ENTRY | 0..* | `List<PARTICIPATION>` | left out |  | Participations are left out (EVENT_CONTEXT). |
| `workflow_id` | ENTRY | 0..1 | `OBJECT_REF` | left out |  | A reference into a workflow engine, which a contract does not hold. |
| `subject` | ENTRY | 1..1 | `PARTY_PROXY` | constant |  | PARTY_SELF: the subject of the EHR. A contract records data about its subject only. |
| `provider` | ENTRY | 0..1 | `PARTY_PROXY` | left out |  | A party that templates rarely constrain. |
| `name` | LOCATABLE | 1..1 | `DV_TEXT` | from the template |  | The name of the template node. A name the template codes is a DV_CODED_TEXT; when it is a choice of codes, the row holds it in `<x>_name` (section 9.7). |
| `archetype_node_id` | LOCATABLE | 1..1 | `String` | from the template |  | The node id, or the archetype id at an archetype root. |
| `uid` | LOCATABLE | 0..1 | `UID_BASED_ID` | assigned on commit |  | The CDR gives identifiers to the objects it stores. |
| `links` | LOCATABLE | 0..* | `List<LINK>` | left out |  | A link points at another object by its URI in the CDR, which the contract does not hold. |
| `archetype_details` | LOCATABLE | 0..1 | `ARCHETYPED` | from the template |  | The archetype id, the template id and the RM version. |
| `feeder_audit` | LOCATABLE | 0..1 | `FEEDER_AUDIT` | left out |  | The export does not record the feeder system yet (section 3.2). |

#### ISM_TRANSITION

> Model of a transition in the Instruction State Machine, caused by a careflow step. The attributes document the careflow step as well as the ISM transition.

Inherits from `PATHABLE`.

| attribute | from | occurrences | type | treatment | columns | reason |
|---|---|---|---|---|---|---|
| `current_state` |  | 1..1 | `DV_CODED_TEXT` | from the template |  | Completed, or the state of the one step the template keeps (section 9.13). |
| `transition` |  | 0..1 | `DV_CODED_TEXT` | left out |  | A change of the state machine, which describes the workflow, not what was done (section 9.13). |
| `careflow_step` |  | 0..1 | `DV_CODED_TEXT` | from the template |  | The template's completed careflow step; none when it has more than one (section 9.13). |
| `reason` |  | 0..* | `List<DV_TEXT>` | left out |  | Archetypes model a reason as an element of the description (section 9.13). |

#### INSTRUCTION_DETAILS

> Used to record details of the Instruction causing an Action.

Inherits from `PATHABLE`.

| attribute | from | occurrences | type | treatment | columns | reason |
|---|---|---|---|---|---|---|
| `instruction_id` |  | 1..1 | `LOCATABLE_REF` | left out |  | ACTION.instruction_details is left out (section 9.13). |
| `activity_id` |  | 1..1 | `String` | left out |  | ACTION.instruction_details is left out (section 9.13). |
| `wf_details` |  | 0..1 | `ITEM_STRUCTURE` | left out |  | ACTION.instruction_details is left out (section 9.13). |

#### INSTRUCTION

> Used to specify actions in the future. Enables simple and complex specifications to be expressed, including in a fully-computable workflow form. Used for any actionable statement such as medication and therapeutic orders, monitoring, recall and review. Enough details must be provided for the specification to be directly executed by an actor, either human or machine.

Inherits from `CARE_ENTRY`.

| attribute | from | occurrences | type | treatment | columns | reason |
|---|---|---|---|---|---|---|
| `narrative` |  | 1..1 | `DV_TEXT` | from the template |  | The name of the instruction in the template. The RM requires a narrative, but what the instruction says is in the elements of its activity, which are columns; a narrative column would repeat them (section 9.11). |
| `expiry_time` |  | 0..1 | `DV_DATE_TIME` | left out |  | A time for workflow, not part of what the modeller defines (section 9.11). |
| `wf_definition` |  | 0..1 | `DV_PARSABLE` | left out |  | An expression for a workflow engine. |
| `activities` |  | 0..* | `List<ACTIVITY>` | flattened, no prefix | `the columns of the activity's description` | At most one activity in each instruction, which merges into the instruction's row (section 9.11). |
| `protocol` | CARE_ENTRY | 0..1 | `ITEM_STRUCTURE` | flattened | `the columns of its elements` | The elements that the template defines merge into the entry's row (section 9.2). |
| `guideline_id` | CARE_ENTRY | 0..1 | `OBJECT_REF` | left out |  | A reference to a guideline, which a template does not constrain. |
| `language` | ENTRY | 1..1 | `CODE_PHRASE` | export setting |  | The language of the composition (COMPOSITION.language). |
| `encoding` | ENTRY | 1..1 | `CODE_PHRASE` | constant |  | UTF-8 (IANA_character-sets). |
| `other_participations` | ENTRY | 0..* | `List<PARTICIPATION>` | left out |  | Participations are left out (EVENT_CONTEXT). |
| `workflow_id` | ENTRY | 0..1 | `OBJECT_REF` | left out |  | A reference into a workflow engine, which a contract does not hold. |
| `subject` | ENTRY | 1..1 | `PARTY_PROXY` | constant |  | PARTY_SELF: the subject of the EHR. A contract records data about its subject only. |
| `provider` | ENTRY | 0..1 | `PARTY_PROXY` | left out |  | A party that templates rarely constrain. |
| `name` | LOCATABLE | 1..1 | `DV_TEXT` | from the template |  | The name of the template node. A name the template codes is a DV_CODED_TEXT; when it is a choice of codes, the row holds it in `<x>_name` (section 9.7). |
| `archetype_node_id` | LOCATABLE | 1..1 | `String` | from the template |  | The node id, or the archetype id at an archetype root. |
| `uid` | LOCATABLE | 0..1 | `UID_BASED_ID` | assigned on commit |  | The CDR gives identifiers to the objects it stores. |
| `links` | LOCATABLE | 0..* | `List<LINK>` | left out |  | A link points at another object by its URI in the CDR, which the contract does not hold. |
| `archetype_details` | LOCATABLE | 0..1 | `ARCHETYPED` | from the template |  | The archetype id, the template id and the RM version. |
| `feeder_audit` | LOCATABLE | 0..1 | `FEEDER_AUDIT` | left out |  | The export does not record the feeder system yet (section 3.2). |

#### ACTIVITY

> Defines a single activity within an Instruction, such as a medication administration.

Inherits from `LOCATABLE`.

| attribute | from | occurrences | type | treatment | columns | reason |
|---|---|---|---|---|---|---|
| `timing` |  | 0..1 | `DV_PARSABLE` | left out |  | A parsable string for machines. When an archetype models timing, it does so with elements, such as CLUSTER.timing_daily, which are columns (section 9.11). |
| `action_archetype_id` |  | 1..1 | `String` | from the template |  | The template's pattern; else /.*/, any ACTION. |
| `description` |  | 1..1 | `ITEM_STRUCTURE` | flattened, no prefix | `the columns of its elements` | The elements that the template defines merge into the instruction's row (section 9.11). |
| `name` | LOCATABLE | 1..1 | `DV_TEXT` | from the template |  | The name of the template node. A name the template codes is a DV_CODED_TEXT; when it is a choice of codes, the row holds it in `<x>_name` (section 9.7). |
| `archetype_node_id` | LOCATABLE | 1..1 | `String` | from the template |  | The node id, or the archetype id at an archetype root. |
| `uid` | LOCATABLE | 0..1 | `UID_BASED_ID` | assigned on commit |  | The CDR gives identifiers to the objects it stores. |
| `links` | LOCATABLE | 0..* | `List<LINK>` | left out |  | A link points at another object by its URI in the CDR, which the contract does not hold. |
| `archetype_details` | LOCATABLE | 0..1 | `ARCHETYPED` | from the template |  | The archetype id, the template id and the RM version. |
| `feeder_audit` | LOCATABLE | 0..1 | `FEEDER_AUDIT` | left out |  | The export does not record the feeder system yet (section 3.2). |

<!-- END GENERATED APPENDIX -->
