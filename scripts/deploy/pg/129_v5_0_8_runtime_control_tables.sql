-- Platform-managed records are accessed through the application owner.
-- Keep business rows intact when upgrading a previously provisioned database.
REVOKE ALL ON public.cx_task_origins, public.cx_business_receipts,
    public.cx_task_sdd_links, public.cx_task_migration_control,
    public.cx_task_business_links, public.cx_dept_leader_org_scope,
    public.cx_context_merges FROM PUBLIC, ai_agent_runtime;
