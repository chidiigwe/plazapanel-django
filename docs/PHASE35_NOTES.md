# Phase 35 Notes

Phase 35 finalizes production HTTPS readiness for PlazaPanel.

## Goals

- Add public-domain configuration helper.
- Add HTTPS hardening toggle helper.
- Add Certbot readiness checks.
- Avoid locking the administrator out by enabling secure cookies before HTTPS is confirmed.
- Provide safe rollback steps.

## Recommended sequence

1. Run `bash apply_phase35.sh`.
2. Enter the public domain when prompted.
3. Let the script keep HTTPS hardening off first.
4. Confirm that the domain opens in the browser over HTTPS.
5. Re-run the script with hardening enabled, or use `scripts/phase35_enable_https_hardening.sh`.
