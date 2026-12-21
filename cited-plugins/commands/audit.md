---
name: audit
description: Run a GEO audit on a business
user_invocable: true
arguments:
  - name: business
    description: Business website, name or ID (optional, will ask if not provided)
    required: false
---

Check whether AI assistants cite a business, using Cited.

If `$ARGUMENTS` names a website, business or business ID, use it. Otherwise call `get_business` to list businesses and ask the user to pick one, or ask for their website.

Follow the geo-audit skill: `account_status` first, the free audit when there is no account, otherwise the question set, the quote, `run_audit` once the user approves the price, then `get_audit` until it finishes. Present the results with what to fix first.

If the user gives a voucher code and a website, call `run_audit` with `url` and `voucher` instead: the voucher pays for a full audit in that one call (see "Audit paid by a voucher" in the geo-audit skill).

Once it finishes, the user can have the Executive Report, the Action Plan or the Advanced Report: `get_audit` (or `check_audit`) with `report` and `format="markdown"` returns one as a file to save or forward (a long one in parts: read every `part` with its `revision` and join them in order). `downloads` has each report as a PDF.

After showing results, offer the geo-recommend workflow for the fixes.
