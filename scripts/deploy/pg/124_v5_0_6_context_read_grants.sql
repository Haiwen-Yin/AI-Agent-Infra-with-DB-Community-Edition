CREATE TABLE IF NOT EXISTS public.cx_context_read_grants (
    context_id bigint NOT NULL REFERENCES public.workspace_context(context_id) ON DELETE CASCADE,
    agent_id varchar(128) NOT NULL REFERENCES public.cx_principals(principal_id) ON DELETE CASCADE,
    PRIMARY KEY(context_id, agent_id)
);
REVOKE ALL ON public.cx_context_read_grants FROM PUBLIC, ai_agent_runtime;

CREATE OR REPLACE VIEW public.cx_agent_context_read WITH (security_barrier=true) AS
SELECT c.* FROM public.workspace_context c
WHERE EXISTS (
    SELECT 1 FROM public.agent_db_identity i
    JOIN public.cx_principals p ON p.principal_id=i.agent_id
    WHERE i.role_name=SESSION_USER AND p.status='ACTIVE' AND p.principal_type='AGENT'
      AND i.agent_id=public.current_agent_identity()
      AND (c.agent_id=i.agent_id OR (c.visibility='SHARED' AND EXISTS (
          SELECT 1 FROM public.cx_context_read_grants g WHERE g.context_id=c.context_id AND g.agent_id=i.agent_id
      )))
);
REVOKE ALL ON public.cx_agent_context_read FROM PUBLIC, ai_agent_runtime;
GRANT SELECT ON public.cx_agent_context_read TO ai_agent_runtime;
