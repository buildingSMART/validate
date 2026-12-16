A catalogue of
all [Validation Service Rule Definitions](https://buildingsmart.github.io/ifc-gherkin-rules/branches/main/features/index.html)
and [Behave Step Implementations](https://buildingsmart.github.io/ifc-gherkin-rules/branches/main/steps/index.html)
is also available for additional reference.

## Version policy

The Validation Service utilizes semantic versioning as follows:

`major.minor.patch.fix`

Individual gherkin rules are versioned with a single digit.

Rule versions are incremented for any change in validation behavior.

Rule versions are not incremented for inor revisions such as
corrections of typos.

### Rules freeze

Development of new rules wraps up in December of each calendar year
in preparation for the release of the next major version by the end of Q1
in the following calendar year.

After the release of a new major version, any additional bug fixes
and new rules are typically held for the next major release.

Exceptions to this policy:

1. New industry best practice rules may be added in a minor release.
2. Errors in rule logic that are generating false positives for normative rules.

Industy best practice rules only raise warnings (not errors) and therefore
do not officially affect the overall status of compliance for any particular version
of a software tool.

Errors in rule logic generating false positives could potentially result
in an incorrect assessment of a software tool's compliance as reported on
the scorecards.
In this scenario, releasing a rule fix in a minor version works to benefit
implementers by providing an improved assessment of IFC exports.

#### Rule changes since major version 1.0.0

| Rule   | rule version | Validation Service version |
|--------|--------------|----------------------------|
| ALB023 | v3           | v1.0.5                     |
| ALS005 | v4           | v1.0.5                     |
| ALS006 | v2           | v1.0.5                     | 
| GRF004 | v2           | v1.0.4                     |
| GRF005 | v2           | v1.0.4                     |
| GRF007 | v2           | v1.0.4                     |
| IFC102 | v6           | v1.0.6                     |
| IFC106 | v1           | v1.0.1                     |
| IFC430 | v3           | v1.0.6                     |
| IFC431 | v3           | v1.0.6                     |
| PSE001 | v4           | v1.0.6                     |
| RFT000 | v1           | v1.0.4                     |

#### New rules introduced in major version 2.0.0

| Rule   | description                      |
|--------|----------------------------------|
| IFC230 | IFC2X3 CoordinationView MVD      |
| IFC400 | IFC4 ReferenceView MVD           |
| PJS004 | Unit definitions for properties  |
| PSE003 | Absence of deprecated properties |
| RFT001 | Referent nesting                 |

#### Rule fixes incorporated in major version 2.0.0

| Rule   | rule version | Notes                              |
|--------|--------------|------------------------------------|
| GEM002 | v3           |                                    |
| GEM004 | v4           |                                    |
| GRF002 | v1           | change in feature description only |
| GRF004 | v3           |                                    |
| GRF005 | v3           |                                    |
| GRF008 | v2           |                                    |
| IFC102 | v7           |                                    |


