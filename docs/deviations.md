# Deviations from preregistration.md (with reason)


## Plan changes (not to the pre-registration)

- 2026-12-02, PLAN 5 step 3 and 11.8: Worker writes to Neon are batched once per 30-minute cycle, and KV is written only when a service's status changed. Reason: as written, a write every 3 minutes keeps Neon awake (about 180 compute-hours against 100) and KV writes would reach about 1,440 a day against 1,000. Live status is unaffected.
