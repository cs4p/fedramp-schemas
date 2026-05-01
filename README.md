# schemas
JSON Schemas for Marketplace and other information required by FedRAMP.

## Schemas

| File | Title | Description |
|------|-------|-------------|
| `20xSubmissionSchema.json` | FedRAMP System Assessment Submission | Schema for Cloud Service Providers (CSPs) to submit system information for FedRAMP 20x authorization. Covers service identification, contact information, and Key Security Indicators (KSIs) including security achievements, tests, and evidence. |
| `marketplace-cloud-service-offering.schema.json` | Cloud Service Offering | Schema for a CSP's FedRAMP Marketplace listing. Covers provider and offering details, service/deployment model, business functions, certified services, third-party dependencies, trust center, customer responsibilities, and package access instructions. |
| `RV5.documentation.schema.json` | FedRAMP Rev5 Documentation | Schema for NIST SP 800-53 Rev5 control documentation. Captures FedRAMP-specific guidance and parameter assignments per control, with support for uniform (`all_classes`) or impact-level-specific (`varies_by_class`) requirements across system classes a (LI-SaaS), b (Low), c (Moderate), and d (High). |

## Generating Rev5 control data

`RV5.documentation.json` is generated from the FedRAMP Security Controls Baseline Excel file using the transform script:

```bash
python transform_baseline.py [xlsx_path] [-o output_path]
```

Defaults to `FedRAMP_Security_Controls_Baseline_Update_For_CR-26.xlsx` as input and `RV5.documentation.json` as output. Requires `openpyxl`:

```bash
pip install openpyxl
```

The script reads the High, Moderate, Low, and LI-SaaS Baseline sheets and outputs only controls that have FedRAMP-specific guidance text or parameter assignments.
