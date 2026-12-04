CREATE OR REPLACE FUNCTION public.cx_checkpoint_branch_parent() RETURNS trigger
LANGUAGE plpgsql SET search_path=pg_catalog,public AS $parent$
BEGIN
    IF NEW.source_context_id IS NOT NULL THEN
        SELECT branch_id INTO STRICT NEW.parent_branch_id FROM public.workspace_context
        WHERE context_id = NEW.source_context_id AND workspace_id = NEW.workspace_id;
    END IF;
    RETURN NEW;
END;
$parent$;

DO $install$
BEGIN
    CREATE OR REPLACE TRIGGER cx_checkpoint_branch_parent BEFORE INSERT ON public.context_branches
        FOR EACH ROW EXECUTE FUNCTION public.cx_checkpoint_branch_parent();
END;
$install$;

UPDATE public.context_branches b SET parent_branch_id = c.branch_id
FROM public.workspace_context c
WHERE c.context_id = b.source_context_id AND c.workspace_id = b.workspace_id
  AND b.parent_branch_id IS DISTINCT FROM c.branch_id;
