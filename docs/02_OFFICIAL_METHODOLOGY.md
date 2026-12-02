# Official assessment methodology (what we can and cannot implement)

**Primary source:** NDRSC *Disaster Relief Services Guideline 10/2026*, "Guideline for Implementing the Resettlement Programme for Houses Completely Damaged by Landslides Caused by Cyclone Ditwah, Houses at High Risk of Landslides, and Houses Completely Damaged by Floods and Other Natural Disasters". Issued by NDRSC with NBRO (Disaster Management Division). **Effective from 30.06.2026.** English version, section 5, read in full on 2 Dec 2026.
Download page: http://www.ndrsc.gov.lk/web/index.php?option=com_phocadownload&view=category&id=2&Itemid=75&lang=en (file `10-2026_english.pdf`; Sinhala and Tamil versions also listed).

It supplements NDRSC/02/04/10 (06.01.2026 and 14.01.2026), issued under Budget Circulars 8/2025 and 8/2025(i), and Guidelines 3/2026 and 3/2026(I).

## 1. Completely damaged house (s5): "any one of" these
| Rule | Text (paraphrased closely) | Saakshi handling |
| --- | --- | --- |
| 5.I | >= 65% of the entire structure has sustained damage | Weighted calc on **officer-entered** component fractions (see 5.V) |
| 5.II | NBRO recommends unsuitable for habitation (high landslide risk) | Document field: `nbro_certificate` present/absent |
| 5.III | Meets any one indicator in the NBRO table (below) | Per-indicator status: visible evidence + measurement field |
| 5.IV | Horizontal/vertical level or settlement exceeds ultimate limit 1/150 (0.0067) | Measurement field only |
| 5.V | "Rough percentages may be taken into consideration" (weights below) | Calculator; flagged **advisory** |
| 5.VI | Temporary house (meets >= 1 of: no permanent foundation >= 450 mm; temporary walls; non-permanent roof) => considered completely damaged | AI proposes materials from frames; officer confirms; code decides |
| 5.VII | Partially damaged house at end of life / uneconomic to renovate => treated as completely damaged on rural committee recommendation + divisional committee approval | Out of scope (committee judgement); free-text note only |
| 5.VIII | **Final decision: Divisional Valuation Committee.** Appeals: District Valuation Committee and District DM & Relief Services Committee | Report addressed to the Divisional Valuation Committee |

### 5.III NBRO indicator table (as listed)
| Group | Indicators | Thresholds in text | Visible on video? |
| --- | --- | --- | --- |
| Foundation damage / settlement | visible cracks; soil erosion under foundation; differential-settlement cracking; tilting walls/concrete; jammed door/window frames; loss of support from water flow/landslide; foundations exposed on visually unstable slopes | foundation affected over **> 40% of its total length** | presence yes; % length needs measuring |
| Load-bearing walls | tilting/leaning or rapidly widening cracks; wall cracking or spalling; jammed frames | tilt **> 25 mm**; load-bearing capacity reduced **> 35%** | presence yes; mm and % no |
| Tilting | building tilt via walls/columns (out-of-plumb) | ultimate limit **1/150 (0.0067)** | no (instrument) |
| Severe structural cracks (RCC) | further widening of cracks or spalling; failure of structural connections | cracks/spalling **> 0.3 mm**; structural engineer advice required | presence yes; width no |
| Landslide interaction | back/front slope movement; retaining wall cracking/failure; active ground movement; ground tension cracks; slope/embankment failure | NBRO recommendation required | presence partly; decision NBRO |
| NBRO unsuitable | houses recommended unsuitable for habitation by NBRO | n/a | no (document) |
| Continuous cracking | continuous occurrence of cracks in ground or building | n/a | presence yes |

### 5.V Rough component percentages (of gross value of building)
| Component | Load-bearing wall building | Concrete (RC) building |
| --- | --- | --- |
| Foundation + load-bearing walls / foundation + reinforced concrete | 70 | 40 |
| Walls (with finishes) | (in the 70) | 35 |
| Roof | 15 | 10 |
| Electrical system | 10 | 10 |
| Floor | 5 | 5 |
| **Total** | **100** | **100** |

### 5.VI Temporary-house materials
- No permanent foundation: no concrete/rubble/brick foundation at least 450 mm below ground.
- Temporary walls: polythene/tarpaulin, tin sheets, reeds/illuk grass, planks, wattle-and-daub without mud infill, cardboard/plastic, or bricks/blocks bound with mud instead of cement mortar.
- Non-permanent roof: illuk grass/reeds, tarpaulin, non-permanent tin roofing.

## 2. Partially damaged houses: NO equivalent visual rule-set found
- MoD revised approach: Rs 300,000 + Rs 200,000 after verified repair progress, without formal technical assessment, for houses on the initial list (Sunday Times, 25 Jan 2026).
- Budget Circular 08/2025(i) (20 Dec 2025): reportedly up to Rs 500,000 without technical assessment; up to Rs 5M where a technical assessment report confirms substantial structural damage; requires **GN certification and photographic evidence** (secondary source: Law & Society Trust review, Mar 2026; circular not read directly).
- NBRO *Rate Structure for Damage Assessment of Disaster Affected Buildings in Sri Lanka* (letter dated 2020) is a bill of quantities per element (unit, unit rate, material, labour, damaged quantity, total quantity, damaged %, payment). **Needs measured quantities.** Applicability to Ditwah not verified.

## 3. Unresolved policy issues (state these openly in the submission)
1. Whether 5.I's "65% of the entire structure" is the value-weighted % from 5.V (5.V says "may be taken into consideration").
2. Whether the 2020 NBRO rate structure governs Ditwah partial-damage assessments.
3. Contents of NDRSC/02/04/10 (Sinhala, scanned): not yet read.
4. The terms "National Building Research Institute (NBRI)" and "NBRO" are used for the same body in the English text.
