# Milestone 08 — Database Backup & Disaster Recovery (`M08.19`)

> **Status:** Procedures documented; live managed PostgreSQL backup & restoration test `Requires external configuration` (after Neon/Supabase production provisioning).

---

## 1. Recovery Objectives (Proposed for Owner Approval)
- **RPO (Recovery Point Objective):** `<= 24 hours` (Neon PITR supports minute-level restore within retention window).
- **RTO (Recovery Time Objective):** `<= 8 hours` (Neon instant branch restore typically completes in `< 15 minutes`).

---

## 2. Backup & Restoration Flow

```mermaid
flowchart LR
  ProdPG[("Production PostgreSQL")] -->|"Continuous WAL + Daily Snapshots"| Vault["Encrypted Managed Backup Storage"]
  Vault -->|"Non-destructive restore"| StagingPG[("Isolated Recovery Branch / DB")]
  StagingPG --> Verify["Verify Schema, RLS, Orgs, Competitors, Reports, Subscriptions"]
  Verify -->|"Only after owner approval"| Cutover["Update DATABASE_URL -> Redeploy API"]
```

---

## 3. Non-Destructive Restoration Drill Checklist
Never restore over production during a test. Run quarterly against a separate branch/database:
1. Restore latest snapshot/PITR timestamp into a dedicated `recovery-drill` branch.
2. Run `alembic current` to confirm schema version (`0016_m07_rls_and_grants`).
3. Verify row counts for `users`, `organizations`, `competitors`, `normalized_observations`, `intelligence_insights`, `reports`, `subscriptions`, and `payments`.
4. Verify PostgreSQL RLS (`relrowsecurity = true AND relforcerowsecurity = true`) on all tenant tables.
5. Record actual recovery duration and tear down the drill branch.
