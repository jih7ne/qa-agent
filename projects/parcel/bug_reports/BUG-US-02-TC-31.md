# BUG-US-02-TC-31: A parcel can be registered with a recipient made only of a zero-width space

* Story: US-02, AC3
* Failing test cases: TC-31
* Severity (proposed): low
* Evidence: US-02-loop-20261225-170215.json
* Status: to confirm by a human

## Steps to reproduce

1. POST /parcels with body {"recipient": "\\u200b", "weight": 2.5}

## Expected result

Error 400. The story says a recipient with no visible character counts as empty.

## Actual result

POST /parcels with body {"recipient": "\\u200b", "weight": 2.5} answered 201 Created instead of 400. The test output does not show the response body.

## Impact

A customer who submits a recipient containing only this invisible character, for example through copy and paste, gets no error, and the parcel is registered with a recipient that looks blank. The other blank recipients tested (empty, spaces, tab and line break, non-breaking space) are correctly rejected.

## Possible cause (not confirmed)

Hypothesis, code not seen: the empty check may only strip standard whitespace. The zero-width space (U+200B) is not classed as whitespace in Unicode, so it would remain after stripping and the recipient would be treated as non-empty.

