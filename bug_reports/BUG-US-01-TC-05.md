# BUG-US-01-TC-05: Existing parcel 0012345678 is reported as not found

- Story: US-01, AC1
- Test case: TC-05
- Severity (proposed): medium
- Evidence: loop-20261225-152715.json
- Status: to confirm by a human

## Steps to reproduce

1. Precondition: the fixed test data contains a parcel whose number starts with 0 (see questions)
2. Send GET /parcels/{number} with that number, including its leading zero

## Expected result

Status 200. Body: number is a 10-character string with the leading zero kept, status is the one defined in the test data.

## Actual result

GET /parcels/0012345678 returned status 404 (Not Found). Expected: status 200 with number "0012345678" (leading zeros kept) and status "registered".

## Impact

A customer looking up parcel 0012345678 is told it does not exist and cannot see its status. Other parcels whose number starts with 0 may be affected too, but only this number was reported as failing. The other 19 tests in the run passed.

## Possible cause (not confirmed)

Hypothesis, not confirmed because the app code was not inspected: the app may drop the leading zeros before the lookup (for example, by treating the number as an integer), or the parcel may be missing from the app's data.
