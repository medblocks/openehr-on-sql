# Test templates

Operational templates (ADL 1.4) used by the tests. They are copied from the test resources of the openFHIR project (github.com/medblocks/openFHIR) and are built from CKM archetypes.

| file | template id | what it exercises |
| --- | --- | --- |
| `blood_pressure.opt` | Blood Pressure | one observation with a point event and a 24 hour interval event, an element named "Position" |
| `growth_chart.opt` | Growth chart | four observations, two events each, repeating elements, an element named "Position" |
| `news2.opt` | NEWS2 Encounter Parent | ordinals, proportions, a slot cluster with a repeating element, interval events |
| `kds_diagnose.opt` | KDS_Diagnose | an evaluation, slot clusters in the entry and in `other_context`, external value sets |

These were made for this project:

| file | template id | what it exercises |
| --- | --- | --- |
| `medication_order.opt` | medication_order_ignite.v0 | an instruction with one activity, a repeating cluster inside the activity, `CLUSTER.timing_daily` (section 9.11) |
| `admin_test.opt` | admin_test_v0 | an admin entry, `openEHR-EHR-ADMIN_ENTRY.triage.v0`, in an encounter composition (section 9.12) |
| `procedure.opt` | procedure_management_ignite.v0 | an action, `openEHR-EHR-ACTION.procedure.v1`, with one completed careflow step and clusters in its description (section 9.13) |

The templates below come from the international openEHR Clinical Knowledge Manager (ckm.openehr.org), each as CKM's own OPT export, unchanged. The CKM id gives the source: `https://ckm.openehr.org/ckm/rest/v1/templates/<CKM id>/opt`. They were picked from all 305 templates CKM published on 2026-12-09, as the smallest set that covers the most Reference Model features the other templates do not.

| file | CKM id | template id | what it exercises |
| --- | --- | --- | --- |
| `international_patient_summary.opt` | 1013.26.376 | International Patient Summary | sections, elements that allow a choice of data types, ACTION, INSTRUCTION, element names constrained to coded text |
| `treat_registry.opt` | 1013.26.40 | TREAT Registry report | specialised node ids (`at0000.1`), DV_EHR_URI, DV_ORDINAL, ITEM_LIST, constraint references, names over 63 bytes |
| `covid19_infection_report.opt` | 1013.26.271 | openEHR-Confirmed Covid-19 infection report.v0 | ADMIN_ENTRY, external terminologies other than SNOMED CT and LOINC, fixed external codes |
| `ccta_report.opt` | 1013.26.386 | CCTA report | interval events with a math function, DV_INTERVAL of durations, a large template (588 columns, 93 tables) |
| `molecular_pathology.opt` | 1013.26.249 | Molecular Pathology Report | DV_MULTIMEDIA, DV_PARSABLE, DV_IDENTIFIER, DV_URI, slot clusters nested in slot clusters |
| `breast_tumour_size.opt` | 1013.26.379 | Pathological breast tumour size | an element whose DV_INTERVAL has no type for its bounds in the OPT, which has no columns (section 10.4) |
| `ereferral.opt` | 1013.26.2 | eReferral | an instruction with participations and slot clusters in its protocol |

Licence: CKM gives no licence for the collection. `covid19_infection_report.opt` and `molecular_pathology.opt` state CC-BY-SA 4.0 in their own `licence` metadata. The others leave that field empty; the archetypes they are built from are published on CKM under CC-BY-SA. All are kept unchanged, so their authorship and licence metadata stay with them.

When a CDR refuses a composition that a contract allowed, `tests/test_export.py` can mark it, with the reason, in `REFUSED`. It is empty: both CDRs accept every composition of every template here.

`news2.opt` is changed in one way: each ordinal `<symbol>` gets the empty `<value></value>` that the OPT 1.4 XML schema requires (DV_CODED_TEXT.value). The file as exported had none, and a strict CDR (FerroEHR) refuses it.
