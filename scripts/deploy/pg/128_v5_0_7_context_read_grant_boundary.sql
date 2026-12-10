-- Re-establish the context-read ACL after legacy Agent provisioning.
REVOKE ALL ON public.cx_context_read_grants FROM PUBLIC, ai_agent_runtime;
REVOKE ALL ON public.cx_agent_context_read FROM PUBLIC, ai_agent_runtime;
GRANT SELECT ON public.cx_agent_context_read TO ai_agent_runtime;
