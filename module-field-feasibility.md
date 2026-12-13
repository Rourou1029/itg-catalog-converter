# Power Module review and the 91-column template

The preview keeps original page and table definitions. The current import path remains blocked.

| Source meaning | Existing destination and condition |
|---|---|
| Exact order number, source filename, revision, product category | Product title, pdf_document_name, rev_no and category can carry verified identity and provenance. Ordering examples must be distinguished from illustrative type codes. |
| Explicit maximum package length, width and height in mm | dimension_lmm_max, dimension_wmm_max and height_mm_max apply only to verified maximum dimensions. An unqualified module-size entry cannot establish a maximum. |
| Input/output/driver voltage ranges, typical input and absolute maximum supply voltage | rated_voltagevdc and vrate_v cannot retain rail, range, conditions or absolute-maximum semantics. |
| Peak, per-phase, dual-output continuous and thermally limited current | imaxamps lacks phase, duration and thermal conditions. Irms and Isat fields require definitions absent from these module ratings. |
| Output inductance and switching frequency | inductance_l_uH denotes catalog inductance and frequency has no module operating-range or switching context. Agreement on interpretation would be needed. test_freqmhz stays blank. |
| Notes and conditions | Keep with the source page in review. note, special_note and application stay blank. |

The rendered source page retains subscripts, merged-cell scope, note references and multi-column layout. A blank extracted cell stays blank. Values are never propagated from neighboring cells.
