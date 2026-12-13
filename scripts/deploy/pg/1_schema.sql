--
-- PostgreSQL database dump
--

-- ============================================================
-- Schema owner configuration (adjust if not using default pgsql)
-- ============================================================
\set schema_owner 'pgsql'

\restrict 76Wp7adbaBBB9zy9rLASF86x1AU573WukoerTf6PVwr4lSpRYkaX6XhZf6NLLFa

-- Dumped from database version 18.3
-- Dumped by pg_dump version 18.3

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET transaction_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

DROP POLICY IF EXISTS wt_agent_isolation ON public.workspace_tasks;
DROP POLICY IF EXISTS ws_agent_isolation ON public.workspaces;
DROP POLICY IF EXISTS wca_aiadmin ON public.workspace_context_audit;
DROP POLICY IF EXISTS wc_agent_isolation ON public.workspace_context;
DROP POLICY IF EXISTS spl_agent_isolation ON public.spec_plan_links;
DROP POLICY IF EXISTS spec_meta_end_user ON public.spec_meta;
DROP POLICY IF EXISTS spec_meta_aiadmin ON public.spec_meta;
DROP POLICY IF EXISTS skm_agent_isolation ON public.skill_meta;
DROP POLICY IF EXISTS sat_end_user ON public.skill_access_token;
DROP POLICY IF EXISTS sat_aiadmin ON public.skill_access_token;
DROP POLICY IF EXISTS ldap_aiadmin ON public.ldap_config;
DROP POLICY IF EXISTS knowledge_meta_end_user ON public.knowledge_meta;
DROP POLICY IF EXISTS knowledge_meta_aiadmin ON public.knowledge_meta;
DROP POLICY IF EXISTS harness_meta_end_user ON public.harness_meta;
DROP POLICY IF EXISTS harness_meta_aiadmin ON public.harness_meta;
DROP POLICY IF EXISTS et_agent_isolation ON public.entity_tags;
DROP POLICY IF EXISTS entities_agent_isolation ON public.entities;
DROP POLICY IF EXISTS edges_agent_isolation ON public.entity_edges;
DROP POLICY IF EXISTS eal_agent_isolation ON public.entity_access_log;
DROP POLICY IF EXISTS eaa_end_user ON public.entity_access_audit;
DROP POLICY IF EXISTS eaa_aiadmin ON public.entity_access_audit;
DROP POLICY IF EXISTS col_agent_isolation ON public.agent_collaboration;
DROP POLICY IF EXISTS cl_aiadmin ON public.compliance_log;
DROP POLICY IF EXISTS cb_agent_isolation ON public.context_branches;
DROP POLICY IF EXISTS bml_agent_isolation ON public.branch_merge_log;
DROP POLICY IF EXISTS as_agent_isolation ON public.agent_session;
DROP POLICY IF EXISTS apl_agent_isolation ON public.agent_permission_log;
DROP POLICY IF EXISTS ac_agent_isolation ON public.agent_credentials;
ALTER TABLE IF EXISTS ONLY public.workspace_tasks DROP CONSTRAINT IF EXISTS fk_wt_workspace;
ALTER TABLE IF EXISTS ONLY public.workspace_context DROP CONSTRAINT IF EXISTS fk_wc_workspace;
ALTER TABLE IF EXISTS ONLY public.workspace_context DROP CONSTRAINT IF EXISTS fk_wc_parent;
ALTER TABLE IF EXISTS ONLY public.workspace_context DROP CONSTRAINT IF EXISTS fk_wc_branch;
ALTER TABLE IF EXISTS ONLY public.workspace_context DROP CONSTRAINT IF EXISTS fk_wc_agent;
ALTER TABLE IF EXISTS public.task_plans DROP CONSTRAINT IF EXISTS fk_tp_branch;
ALTER TABLE IF EXISTS public.task_plans DROP CONSTRAINT IF EXISTS fk_tp_agent;
ALTER TABLE IF EXISTS ONLY public.task_steps DROP CONSTRAINT IF EXISTS fk_step_plan;
ALTER TABLE IF EXISTS public.agent_session DROP CONSTRAINT IF EXISTS fk_session_workspace;
ALTER TABLE IF EXISTS public.agent_session DROP CONSTRAINT IF EXISTS fk_session_branch;
ALTER TABLE IF EXISTS public.agent_session DROP CONSTRAINT IF EXISTS fk_session_agent;
ALTER TABLE IF EXISTS ONLY public.knowledge_meta DROP CONSTRAINT IF EXISTS fk_km_entity;
ALTER TABLE IF EXISTS ONLY public.entity_tags DROP CONSTRAINT IF EXISTS fk_et_tag;
ALTER TABLE IF EXISTS ONLY public.entity_tags DROP CONSTRAINT IF EXISTS fk_et_entity;
ALTER TABLE IF EXISTS public.entities DROP CONSTRAINT IF EXISTS fk_entities_workspace;
ALTER TABLE IF EXISTS ONLY public.entity_edges DROP CONSTRAINT IF EXISTS fk_edge_source;
ALTER TABLE IF EXISTS public.entity_access_log DROP CONSTRAINT IF EXISTS fk_eal_agent;
ALTER TABLE IF EXISTS ONLY public.agent_collaboration DROP CONSTRAINT IF EXISTS fk_col_target;
ALTER TABLE IF EXISTS ONLY public.agent_collaboration DROP CONSTRAINT IF EXISTS fk_col_source;
ALTER TABLE IF EXISTS ONLY public.collab_group_members DROP CONSTRAINT IF EXISTS fk_cgm_workspace;
ALTER TABLE IF EXISTS ONLY public.collab_group_members DROP CONSTRAINT IF EXISTS fk_cgm_group;
ALTER TABLE IF EXISTS ONLY public.collab_group_members DROP CONSTRAINT IF EXISTS fk_cgm_agent;
ALTER TABLE IF EXISTS ONLY public.collab_groups DROP CONSTRAINT IF EXISTS fk_cg_workspace;
ALTER TABLE IF EXISTS ONLY public.collab_groups DROP CONSTRAINT IF EXISTS fk_cg_coordinator;
ALTER TABLE IF EXISTS ONLY public.collab_groups DROP CONSTRAINT IF EXISTS fk_cg_branch;
ALTER TABLE IF EXISTS ONLY public.context_branches DROP CONSTRAINT IF EXISTS fk_cb_workspace;
ALTER TABLE IF EXISTS ONLY public.context_branches DROP CONSTRAINT IF EXISTS fk_cb_parent;
ALTER TABLE IF EXISTS ONLY public.context_branches DROP CONSTRAINT IF EXISTS fk_cb_agent;
ALTER TABLE IF EXISTS ONLY public.branch_merge_log DROP CONSTRAINT IF EXISTS fk_bml_tgt;
ALTER TABLE IF EXISTS ONLY public.branch_merge_log DROP CONSTRAINT IF EXISTS fk_bml_src;
ALTER TABLE IF EXISTS ONLY public.agent_registry DROP CONSTRAINT IF EXISTS fk_ar_created_by;
ALTER TABLE IF EXISTS ONLY public.agent_credentials DROP CONSTRAINT IF EXISTS fk_ac_agent;
DROP TRIGGER IF EXISTS trg_workspaces_updated_at ON public.workspaces;
DROP TRIGGER IF EXISTS trg_task_plans_updated_at ON public.task_plans;
DROP TRIGGER IF EXISTS trg_system_users_updated_at ON public.system_users;
DROP TRIGGER IF EXISTS trg_system_config_updated_at ON public.system_config;
DROP TRIGGER IF EXISTS trg_skill_meta_updated_at ON public.skill_meta;
DROP TRIGGER IF EXISTS trg_entities_search_vector ON public.entities;
DROP TRIGGER IF EXISTS trg_collab_groups_updated_at ON public.collab_groups;
DROP TRIGGER IF EXISTS trg_agent_registry_updated_at ON public.agent_registry;
DROP INDEX IF EXISTS public.idx_ws_status;
DROP INDEX IF EXISTS public.idx_ws_owner;
DROP INDEX IF EXISTS public.idx_ws_alias;
DROP INDEX IF EXISTS public.idx_wca_workspace;
DROP INDEX IF EXISTS public.idx_wca_context;
DROP INDEX IF EXISTS public.idx_wc_workspace;
DROP INDEX IF EXISTS public.idx_wc_visibility;
DROP INDEX IF EXISTS public.idx_wc_type;
DROP INDEX IF EXISTS public.idx_wc_branch;
DROP INDEX IF EXISTS public.idx_wc_agent;
DROP INDEX IF EXISTS public.idx_ttc_step;
DROP INDEX IF EXISTS public.idx_ttc_plan;
DROP INDEX IF EXISTS public.idx_ts_plan;
DROP INDEX IF EXISTS public.idx_tp_branch;
DROP INDEX IF EXISTS public.idx_tp_agent;
DROP INDEX IF EXISTS public.idx_td_target;
DROP INDEX IF EXISTS public.idx_td_source;
DROP INDEX IF EXISTS public.idx_tcs_plan;
DROP INDEX IF EXISTS public.idx_spl_spec;
DROP INDEX IF EXISTS public.idx_spl_plan;
DROP INDEX IF EXISTS public.idx_sm_spec_status;
DROP INDEX IF EXISTS public.idx_sm_scope;
DROP INDEX IF EXISTS public.idx_sm_complexity;
DROP INDEX IF EXISTS public.idx_sm_branch;
DROP INDEX IF EXISTS public.idx_skm_type;
DROP INDEX IF EXISTS public.idx_skm_status;
DROP INDEX IF EXISTS public.idx_skm_name;
DROP INDEX IF EXISTS public.idx_sat_skill;
DROP INDEX IF EXISTS public.idx_sat_hash;
DROP INDEX IF EXISTS public.idx_km_topic;
DROP INDEX IF EXISTS public.idx_km_next_review;
DROP INDEX IF EXISTS public.idx_km_domain;
DROP INDEX IF EXISTS public.idx_km_difficulty;
DROP INDEX IF EXISTS public.idx_hm_exec_mode;
DROP INDEX IF EXISTS public.idx_et_tag;
DROP INDEX IF EXISTS public.idx_ee_embedding;
DROP INDEX IF EXISTS public.idx_edges_type;
DROP INDEX IF EXISTS public.idx_edges_target_type;
DROP INDEX IF EXISTS public.idx_edges_target;
DROP INDEX IF EXISTS public.idx_eaa_entity;
DROP INDEX IF EXISTS public.idx_eaa_accessor;
DROP INDEX IF EXISTS public.idx_col_target;
DROP INDEX IF EXISTS public.idx_col_source;
DROP INDEX IF EXISTS public.idx_cl_event;
DROP INDEX IF EXISTS public.idx_cl_created;
DROP INDEX IF EXISTS public.idx_cgm_group;
DROP INDEX IF EXISTS public.idx_cgm_agent;
DROP INDEX IF EXISTS public.idx_cg_workspace;
DROP INDEX IF EXISTS public.idx_cg_type;
DROP INDEX IF EXISTS public.idx_cg_status;
DROP INDEX IF EXISTS public.idx_cb_workspace;
DROP INDEX IF EXISTS public.idx_cb_type;
DROP INDEX IF EXISTS public.idx_cb_status;
DROP INDEX IF EXISTS public.idx_cb_parent;
DROP INDEX IF EXISTS public.idx_cb_agent;
DROP INDEX IF EXISTS public.idx_bml_tgt;
DROP INDEX IF EXISTS public.idx_bml_src;
DROP INDEX IF EXISTS public.idx_ar_user;
DROP INDEX IF EXISTS public.idx_ar_type;
DROP INDEX IF EXISTS public.idx_ar_status;
DROP INDEX IF EXISTS public.idx_ar_role;
DROP INDEX IF EXISTS public.idx_ar_created_by;
DROP INDEX IF EXISTS public.idx_apl_agent;
DROP INDEX IF EXISTS public.idx_ac_user;
DROP INDEX IF EXISTS public.idx_ac_agent;
DROP INDEX IF EXISTS public.idx_ac_active;
DROP INDEX IF EXISTS public.idx_eal_entity;
DROP INDEX IF EXISTS public.idx_eal_time;
DROP INDEX IF EXISTS public.idx_entities_workspace;
DROP INDEX IF EXISTS public.idx_entities_visibility;
DROP INDEX IF EXISTS public.idx_entities_status;
DROP INDEX IF EXISTS public.idx_entities_search;
DROP INDEX IF EXISTS public.idx_entities_owned_by;
DROP INDEX IF EXISTS public.idx_entities_category;
DROP INDEX IF EXISTS public.idx_as_workspace;
DROP INDEX IF EXISTS public.idx_as_predecessor;
DROP INDEX IF EXISTS public.idx_as_owner;
DROP INDEX IF EXISTS public.idx_as_agent;
ALTER TABLE IF EXISTS ONLY public.workspaces DROP CONSTRAINT IF EXISTS workspaces_pkey;
ALTER TABLE IF EXISTS ONLY public.workspace_context DROP CONSTRAINT IF EXISTS workspace_context_pkey;
ALTER TABLE IF EXISTS ONLY public.workspace_context_audit DROP CONSTRAINT IF EXISTS workspace_context_audit_pkey;
ALTER TABLE IF EXISTS ONLY public.tags DROP CONSTRAINT IF EXISTS uk_tags_name;
ALTER TABLE IF EXISTS ONLY public.system_users DROP CONSTRAINT IF EXISTS uk_su_username;
ALTER TABLE IF EXISTS ONLY public.spec_plan_links DROP CONSTRAINT IF EXISTS uk_spl_link;
ALTER TABLE IF EXISTS ONLY public.collab_group_members DROP CONSTRAINT IF EXISTS uk_cgm_membership;
ALTER TABLE IF EXISTS ONLY public.task_tool_calls DROP CONSTRAINT IF EXISTS task_tool_calls_pkey;
ALTER TABLE IF EXISTS ONLY public.task_steps DROP CONSTRAINT IF EXISTS task_steps_pkey;
ALTER TABLE IF EXISTS ONLY public.task_plans_paused DROP CONSTRAINT IF EXISTS task_plans_paused_pkey;
ALTER TABLE IF EXISTS ONLY public.task_plans_default DROP CONSTRAINT IF EXISTS task_plans_default_pkey;
ALTER TABLE IF EXISTS ONLY public.task_plans_completed DROP CONSTRAINT IF EXISTS task_plans_completed_pkey;
ALTER TABLE IF EXISTS ONLY public.task_plans_cancelled DROP CONSTRAINT IF EXISTS task_plans_cancelled_pkey;
ALTER TABLE IF EXISTS ONLY public.task_plans_active DROP CONSTRAINT IF EXISTS task_plans_active_pkey;
ALTER TABLE IF EXISTS ONLY public.task_dependencies DROP CONSTRAINT IF EXISTS task_dependencies_pkey;
ALTER TABLE IF EXISTS ONLY public.task_context_snapshots DROP CONSTRAINT IF EXISTS task_context_snapshots_pkey;
ALTER TABLE IF EXISTS ONLY public.tags DROP CONSTRAINT IF EXISTS tags_pkey;
ALTER TABLE IF EXISTS ONLY public.system_users DROP CONSTRAINT IF EXISTS system_users_pkey;
ALTER TABLE IF EXISTS ONLY public.system_config DROP CONSTRAINT IF EXISTS system_config_pkey;
ALTER TABLE IF EXISTS ONLY public.spec_plan_links DROP CONSTRAINT IF EXISTS spec_plan_links_pkey;
ALTER TABLE IF EXISTS ONLY public.skill_meta DROP CONSTRAINT IF EXISTS skill_meta_pkey;
ALTER TABLE IF EXISTS ONLY public.skill_access_token DROP CONSTRAINT IF EXISTS skill_access_token_token_hash_key;
ALTER TABLE IF EXISTS ONLY public.skill_access_token DROP CONSTRAINT IF EXISTS skill_access_token_pkey;
ALTER TABLE IF EXISTS ONLY public.workspace_tasks DROP CONSTRAINT IF EXISTS pk_workspace_tasks;
ALTER TABLE IF EXISTS ONLY public.task_plans DROP CONSTRAINT IF EXISTS pk_task_plans;
ALTER TABLE IF EXISTS ONLY public.spec_meta DROP CONSTRAINT IF EXISTS pk_spec_meta;
ALTER TABLE IF EXISTS ONLY public.knowledge_meta DROP CONSTRAINT IF EXISTS pk_knowledge_meta;
ALTER TABLE IF EXISTS ONLY public.harness_meta DROP CONSTRAINT IF EXISTS pk_harness_meta;
ALTER TABLE IF EXISTS ONLY public.entity_tags DROP CONSTRAINT IF EXISTS pk_entity_tags;
ALTER TABLE IF EXISTS ONLY public.entity_embeddings DROP CONSTRAINT IF EXISTS pk_entity_embeddings;
ALTER TABLE IF EXISTS ONLY public.ldap_config DROP CONSTRAINT IF EXISTS ldap_config_pkey;
ALTER TABLE IF EXISTS ONLY public.ldap_config DROP CONSTRAINT IF EXISTS ldap_config_config_name_key;
ALTER TABLE IF EXISTS ONLY public.entity_edges DROP CONSTRAINT IF EXISTS entity_edges_pkey;
ALTER TABLE IF EXISTS ONLY public.entity_access_audit DROP CONSTRAINT IF EXISTS entity_access_audit_pkey;
ALTER TABLE IF EXISTS ONLY public.entities_task_output DROP CONSTRAINT IF EXISTS entities_task_output_pkey;
ALTER TABLE IF EXISTS ONLY public.entities_spec DROP CONSTRAINT IF EXISTS entities_spec_pkey;
ALTER TABLE IF EXISTS ONLY public.entities_skill DROP CONSTRAINT IF EXISTS entities_skill_pkey;
ALTER TABLE IF EXISTS ONLY public.entities_other DROP CONSTRAINT IF EXISTS entities_other_pkey;
ALTER TABLE IF EXISTS ONLY public.entities_memory DROP CONSTRAINT IF EXISTS entities_memory_pkey;
ALTER TABLE IF EXISTS ONLY public.entities_knowledge DROP CONSTRAINT IF EXISTS entities_knowledge_pkey;
ALTER TABLE IF EXISTS ONLY public.entities_harness_template DROP CONSTRAINT IF EXISTS entities_harness_template_pkey;
ALTER TABLE IF EXISTS ONLY public.entities_experience DROP CONSTRAINT IF EXISTS entities_experience_pkey;
ALTER TABLE IF EXISTS ONLY public.entities_default DROP CONSTRAINT IF EXISTS entities_default_pkey;
ALTER TABLE IF EXISTS ONLY public.entities DROP CONSTRAINT IF EXISTS pk_entities;
ALTER TABLE IF EXISTS ONLY public.context_branches DROP CONSTRAINT IF EXISTS context_branches_pkey;
ALTER TABLE IF EXISTS ONLY public.compliance_log DROP CONSTRAINT IF EXISTS compliance_log_pkey;
ALTER TABLE IF EXISTS ONLY public.collab_groups DROP CONSTRAINT IF EXISTS collab_groups_pkey;
ALTER TABLE IF EXISTS ONLY public.collab_group_members DROP CONSTRAINT IF EXISTS collab_group_members_pkey;
ALTER TABLE IF EXISTS ONLY public.branch_merge_log DROP CONSTRAINT IF EXISTS branch_merge_log_pkey;
ALTER TABLE IF EXISTS ONLY public.agent_session_inactive DROP CONSTRAINT IF EXISTS agent_session_inactive_pkey;
ALTER TABLE IF EXISTS ONLY public.agent_session_active DROP CONSTRAINT IF EXISTS agent_session_active_pkey;
ALTER TABLE IF EXISTS ONLY public.agent_session DROP CONSTRAINT IF EXISTS pk_agent_session;
ALTER TABLE IF EXISTS ONLY public.agent_registry DROP CONSTRAINT IF EXISTS agent_registry_pkey;
ALTER TABLE IF EXISTS ONLY public.agent_permission_log DROP CONSTRAINT IF EXISTS agent_permission_log_pkey;
ALTER TABLE IF EXISTS ONLY public.agent_credentials DROP CONSTRAINT IF EXISTS agent_credentials_pkey;
ALTER TABLE IF EXISTS ONLY public.agent_collaboration DROP CONSTRAINT IF EXISTS agent_collaboration_pkey;
DROP TABLE IF EXISTS public.workspace_tasks;
DROP TABLE IF EXISTS public.workspace_context_audit;
DROP VIEW IF EXISTS public.v_memory_entities;
DROP VIEW IF EXISTS public.v_entity_graph;
DROP VIEW IF EXISTS public.v_branch_comparison;
DROP TABLE IF EXISTS public.workspace_context;
DROP VIEW IF EXISTS public.v_active_sessions;
DROP TABLE IF EXISTS public.workspaces;
DROP TABLE IF EXISTS public.task_tool_calls;
DROP TABLE IF EXISTS public.task_steps;
DROP TABLE IF EXISTS public.task_plans_paused;
DROP TABLE IF EXISTS public.task_plans_default;
DROP TABLE IF EXISTS public.task_plans_completed;
DROP TABLE IF EXISTS public.task_plans_cancelled;
DROP TABLE IF EXISTS public.task_plans_active;
DROP TABLE IF EXISTS public.task_plans;
DROP TABLE IF EXISTS public.task_dependencies;
DROP TABLE IF EXISTS public.task_context_snapshots;
DROP TABLE IF EXISTS public.tags;
DROP TABLE IF EXISTS public.system_users;
DROP TABLE IF EXISTS public.system_config;
DROP TABLE IF EXISTS public.spec_plan_links;
DROP TABLE IF EXISTS public.spec_meta;
DROP TABLE IF EXISTS public.skill_meta;
DROP TABLE IF EXISTS public.skill_access_token;
DROP TABLE IF EXISTS public.ldap_config;
DROP TABLE IF EXISTS public.knowledge_meta;
DROP TABLE IF EXISTS public.harness_meta;
DROP TABLE IF EXISTS public.entity_tags;
DROP TABLE IF EXISTS public.entity_embeddings;
DROP TABLE IF EXISTS public.entity_edges;
DROP TABLE IF EXISTS public.entity_access_log_max;
DROP TABLE IF EXISTS public.entity_access_log_202606;
DROP TABLE IF EXISTS public.entity_access_log_202605;
DROP TABLE IF EXISTS public.entity_access_log;
DROP TABLE IF EXISTS public.entity_access_audit;
DROP TABLE IF EXISTS public.entities_task_output;
DROP TABLE IF EXISTS public.entities_spec;
DROP TABLE IF EXISTS public.entities_skill;
DROP TABLE IF EXISTS public.entities_other;
DROP TABLE IF EXISTS public.entities_memory;
DROP TABLE IF EXISTS public.entities_knowledge;
DROP TABLE IF EXISTS public.entities_harness_template;
DROP TABLE IF EXISTS public.entities_experience;
DROP TABLE IF EXISTS public.entities_default;
DROP TABLE IF EXISTS public.entities;
DROP TABLE IF EXISTS public.context_branches;
DROP TABLE IF EXISTS public.compliance_log;
DROP TABLE IF EXISTS public.collab_groups;
DROP TABLE IF EXISTS public.collab_group_members;
DROP TABLE IF EXISTS public.branch_merge_log;
DROP TABLE IF EXISTS public.agent_session_inactive;
DROP TABLE IF EXISTS public.agent_session_active;
DROP TABLE IF EXISTS public.agent_session;
DROP TABLE IF EXISTS public.agent_registry;
DROP TABLE IF EXISTS public.agent_permission_log;
DROP TABLE IF EXISTS public.agent_credentials;
DROP TABLE IF EXISTS public.agent_collaboration;
DROP FUNCTION IF EXISTS public.workspace_manager_create(p_workspace_name character varying, p_workspace_type character varying, p_isolation_mode character varying, p_owner_user_id character varying, p_current_agent_id character varying, p_metadata jsonb);
DROP FUNCTION IF EXISTS public.workspace_manager_add_context(p_workspace_id bigint, p_agent_id character varying, p_context_type character varying, p_context_data jsonb, p_session_id bigint, p_parent_context_id bigint, p_branch_id bigint, p_visibility character varying);
DROP FUNCTION IF EXISTS public.update_updated_at_column();
DROP FUNCTION IF EXISTS public.spec_manager_link_plan(p_spec_id bigint, p_plan_id bigint, p_link_type character varying, p_link_strength numeric);
DROP FUNCTION IF EXISTS public.spec_manager_create(p_title character varying, p_content text, p_acceptance_criteria jsonb, p_spec_constraints jsonb, p_spec_scope character varying, p_complexity character varying, p_owned_by_agent character varying, p_workspace_id bigint, p_branch_id bigint);
DROP FUNCTION IF EXISTS public.session_cleanup_expired();
DROP FUNCTION IF EXISTS public.session_cleanup_dormant_agents();
DROP FUNCTION IF EXISTS public.memory_fusion_search(p_query text, p_entity_type character varying, p_limit integer);
DROP FUNCTION IF EXISTS public.memory_fusion_retrieve(p_entity_id bigint);
DROP FUNCTION IF EXISTS public.memory_fusion_create(p_entity_type character varying, p_title character varying, p_content text, p_summary character varying, p_category character varying, p_visibility character varying, p_importance numeric, p_owned_by_agent character varying, p_source_agent character varying, p_workspace_id bigint, p_branch_id bigint);
DROP FUNCTION IF EXISTS public.knowledge_api_validate(p_entity_id bigint, p_status character varying);
DROP FUNCTION IF EXISTS public.knowledge_api_schedule_review(p_entity_id bigint, p_interval_days integer);
DROP FUNCTION IF EXISTS public.knowledge_api_create(p_title character varying, p_content text, p_domain character varying, p_topic character varying, p_difficulty character varying, p_source_type character varying, p_confidence numeric, p_owned_by_agent character varying, p_workspace_id bigint);
DROP FUNCTION IF EXISTS public.entities_search_vector_update();
DROP FUNCTION IF EXISTS public.db_crypto_rotate_key(p_old_key text, p_new_key text);
DROP FUNCTION IF EXISTS public.db_crypto_encrypt(p_plaintext text, p_key text);
DROP FUNCTION IF EXISTS public.db_crypto_decrypt(p_ciphertext text, p_key text);
DROP FUNCTION IF EXISTS public.collab_group_manager_create(p_group_name character varying, p_group_type character varying, p_description text, p_workspace_id bigint, p_coordinator_agent_id character varying, p_sharing_policy character varying);
DROP FUNCTION IF EXISTS public.collab_group_manager_add_member(p_group_id bigint, p_agent_id character varying, p_role character varying);
DROP FUNCTION IF EXISTS public.agent_perm_grant(p_agent_id character varying, p_action character varying, p_target_type character varying, p_target_id character varying, p_details jsonb);
DROP FUNCTION IF EXISTS public.agent_perm_check(p_agent_id character varying, p_action character varying, p_target_type character varying, p_target_id character varying);
-- The prepared PostgreSQL target already enables required extensions in
-- public. Dropping the schema would also drop or block pgvector/AGE and makes
-- a clean Bootstrap Deployment Agent installation fail before any platform
-- object is created.
--
-- Name: public; Type: SCHEMA; Schema: -; Owner: -
--

CREATE SCHEMA IF NOT EXISTS public;

CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public;


--
-- Name: agent_perm_check(character varying, character varying, character varying, character varying); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.agent_perm_check(p_agent_id character varying, p_action character varying, p_target_type character varying, p_target_id character varying) RETURNS boolean
    LANGUAGE plpgsql
    AS $$
DECLARE
    v_count INT;
BEGIN
    SELECT COUNT(*) INTO v_count FROM AGENT_PERMISSION_LOG
    WHERE agent_id = p_agent_id AND action = 'GRANT'
      AND target_type = p_target_type AND target_id = p_target_id;
    RETURN v_count > 0;
END;
$$;


--
-- Name: agent_perm_grant(character varying, character varying, character varying, character varying, jsonb); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.agent_perm_grant(p_agent_id character varying, p_action character varying, p_target_type character varying, p_target_id character varying, p_details jsonb DEFAULT NULL::jsonb) RETURNS bigint
    LANGUAGE plpgsql
    AS $$
DECLARE
    v_log_id BIGINT;
BEGIN
    INSERT INTO AGENT_PERMISSION_LOG (agent_id, action, target_type, target_id, details)
    VALUES (p_agent_id, p_action, p_target_type, p_target_id, p_details)
    RETURNING log_id INTO v_log_id;
    RETURN v_log_id;
END;
$$;


--
-- Name: collab_group_manager_add_member(bigint, character varying, character varying); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.collab_group_manager_add_member(p_group_id bigint, p_agent_id character varying, p_role character varying DEFAULT 'MEMBER'::character varying) RETURNS bigint
    LANGUAGE plpgsql
    AS $$
DECLARE
    v_member_id BIGINT;
BEGIN
    INSERT INTO COLLAB_GROUP_MEMBERS (group_id, agent_id, role)
    VALUES (p_group_id, p_agent_id, p_role)
    RETURNING member_id INTO v_member_id;
    RETURN v_member_id;
END;
$$;


--
-- Name: collab_group_manager_create(character varying, character varying, text, bigint, character varying, character varying); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.collab_group_manager_create(p_group_name character varying, p_group_type character varying DEFAULT 'PROJECT'::character varying, p_description text DEFAULT NULL::text, p_workspace_id bigint DEFAULT NULL::bigint, p_coordinator_agent_id character varying DEFAULT NULL::character varying, p_sharing_policy character varying DEFAULT 'OPEN'::character varying) RETURNS bigint
    LANGUAGE plpgsql
    AS $$
DECLARE
    v_group_id BIGINT;
BEGIN
    INSERT INTO COLLAB_GROUPS (group_name, group_type, description, workspace_id,
        coordinator_agent_id, sharing_policy)
    VALUES (p_group_name, p_group_type, p_description, p_workspace_id,
        p_coordinator_agent_id, p_sharing_policy)
    RETURNING group_id INTO v_group_id;
    RETURN v_group_id;
END;
$$;


--
-- Name: db_crypto_decrypt(text, text); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.db_crypto_decrypt(p_ciphertext text, p_key text DEFAULT NULL::text) RETURNS text
    LANGUAGE plpgsql
    AS $$
DECLARE
    v_key TEXT;
    v_iv BYTEA;
    v_encrypted BYTEA;
BEGIN
    IF p_key IS NULL THEN
        SELECT config_value INTO v_key FROM system_config WHERE config_key = 'credential_encryption_key';
    ELSE
        v_key := p_key;
    END IF;
    v_iv := decode(substring(p_ciphertext, 1, 32), 'hex');
    v_encrypted := decode(substring(p_ciphertext, 33), 'hex');
    RETURN convert_from(decrypt_iv(v_encrypted, v_key::bytea, v_iv, 'aes'), 'UTF8');
END;
$$;


--
-- Name: db_crypto_encrypt(text, text); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.db_crypto_encrypt(p_plaintext text, p_key text DEFAULT NULL::text) RETURNS text
    LANGUAGE plpgsql
    AS $$
DECLARE
    v_key TEXT;
    v_iv BYTEA;
BEGIN
    IF p_key IS NULL THEN
        SELECT config_value INTO v_key FROM system_config WHERE config_key = 'credential_encryption_key';
    ELSE
        v_key := p_key;
    END IF;
    v_iv := gen_random_bytes(16);
    RETURN encode(v_iv || encrypt_iv(p_plaintext::bytea, v_key::bytea, v_iv, 'aes'), 'hex');
END;
$$;


--
-- Name: db_crypto_rotate_key(text, text); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.db_crypto_rotate_key(p_old_key text, p_new_key text) RETURNS integer
    LANGUAGE plpgsql
    AS $$
DECLARE
    v_count INT := 0;
    v_rec RECORD;
    v_decrypted TEXT;
BEGIN
    FOR v_rec IN SELECT credential_id, credential_value FROM agent_credentials WHERE is_active = TRUE LOOP
        v_decrypted := db_crypto_decrypt(v_rec.credential_value, p_old_key);
        UPDATE agent_credentials SET credential_value = db_crypto_encrypt(v_decrypted, p_new_key)
        WHERE credential_id = v_rec.credential_id;
        v_count := v_count + 1;
    END LOOP;
    UPDATE system_config SET config_value = p_new_key WHERE config_key = 'credential_encryption_key';
    RETURN v_count;
END;
$$;


--
-- Name: entities_search_vector_update(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.entities_search_vector_update() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
BEGIN
    NEW.search_vector := 
        setweight(to_tsvector('english', COALESCE(NEW.title, '')), 'A') ||
        setweight(to_tsvector('english', COALESCE(NEW.summary, '')), 'B') ||
        setweight(to_tsvector('english', COALESCE(NEW.content, '')), 'C');
    RETURN NEW;
END;
$$;


--
-- Name: knowledge_api_create(character varying, text, character varying, character varying, character varying, character varying, numeric, character varying, bigint); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.knowledge_api_create(p_title character varying, p_content text, p_domain character varying DEFAULT NULL::character varying, p_topic character varying DEFAULT NULL::character varying, p_difficulty character varying DEFAULT 'INTERMEDIATE'::character varying, p_source_type character varying DEFAULT NULL::character varying, p_confidence numeric DEFAULT NULL::numeric, p_owned_by_agent character varying DEFAULT NULL::character varying, p_workspace_id bigint DEFAULT NULL::bigint) RETURNS bigint
    LANGUAGE plpgsql
    AS $$
DECLARE
    v_entity_id BIGINT;
BEGIN
    INSERT INTO ENTITIES (entity_type, title, content, visibility, importance, owned_by_agent, workspace_id)
    VALUES ('KNOWLEDGE', p_title, p_content, 'SHARED', 7, p_owned_by_agent, p_workspace_id)
    RETURNING entity_id INTO v_entity_id;
    INSERT INTO KNOWLEDGE_META (entity_id, domain, topic, difficulty, source_type, confidence)
    VALUES (v_entity_id, p_domain, p_topic, p_difficulty, p_source_type, p_confidence);
    RETURN v_entity_id;
END;
$$;


--
-- Name: knowledge_api_schedule_review(bigint, integer); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.knowledge_api_schedule_review(p_entity_id bigint, p_interval_days integer DEFAULT 30) RETURNS void
    LANGUAGE plpgsql
    AS $$
BEGIN
    UPDATE KNOWLEDGE_META SET next_review = CURRENT_TIMESTAMP + (p_interval_days || ' days')::INTERVAL
    WHERE entity_id = p_entity_id;
END;
$$;


--
-- Name: knowledge_api_validate(bigint, character varying); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.knowledge_api_validate(p_entity_id bigint, p_status character varying DEFAULT 'VALIDATED'::character varying) RETURNS void
    LANGUAGE plpgsql
    AS $$
BEGIN
    UPDATE KNOWLEDGE_META SET validation_status = p_status,
        review_count = review_count + 1,
        last_reviewed = CURRENT_TIMESTAMP
    WHERE entity_id = p_entity_id;
END;
$$;


--
-- Name: memory_fusion_create(character varying, character varying, text, character varying, character varying, character varying, numeric, character varying, character varying, bigint, bigint); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.memory_fusion_create(p_entity_type character varying, p_title character varying, p_content text, p_summary character varying DEFAULT NULL::character varying, p_category character varying DEFAULT NULL::character varying, p_visibility character varying DEFAULT 'SHARED'::character varying, p_importance numeric DEFAULT 5, p_owned_by_agent character varying DEFAULT NULL::character varying, p_source_agent character varying DEFAULT NULL::character varying, p_workspace_id bigint DEFAULT NULL::bigint, p_branch_id bigint DEFAULT NULL::bigint) RETURNS bigint
    LANGUAGE plpgsql
    AS $$
DECLARE
    v_entity_id BIGINT;
BEGIN
    INSERT INTO ENTITIES (entity_type, title, content, summary, category, visibility, importance,
        owned_by_agent, source_agent, workspace_id, branch_id)
    VALUES (p_entity_type, p_title, p_content, p_summary, p_category, p_visibility, p_importance,
        p_owned_by_agent, p_source_agent, p_workspace_id, p_branch_id)
    RETURNING entity_id INTO v_entity_id;
    RETURN v_entity_id;
END;
$$;


--
-- Name: memory_fusion_retrieve(bigint); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.memory_fusion_retrieve(p_entity_id bigint) RETURNS TABLE(entity_id bigint, entity_type character varying, title character varying, content text, summary character varying, category character varying, status character varying, importance numeric, owned_by_agent character varying, visibility character varying, workspace_id bigint, retrieval_count integer, created_at timestamp without time zone, updated_at timestamp without time zone)
    LANGUAGE plpgsql
    AS $$
BEGIN
    UPDATE ENTITIES SET retrieval_count = retrieval_count + 1 WHERE entity_id = p_entity_id;
    RETURN QUERY SELECT e.entity_id, e.entity_type, e.title, e.content, e.summary, e.category,
        e.status, e.importance, e.owned_by_agent, e.visibility, e.workspace_id,
        e.retrieval_count, e.created_at, e.updated_at
    FROM ENTITIES e WHERE e.entity_id = p_entity_id;
    RETURN;
END;
$$;


--
-- Name: memory_fusion_search(text, character varying, integer); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.memory_fusion_search(p_query text, p_entity_type character varying DEFAULT NULL::character varying, p_limit integer DEFAULT 20) RETURNS TABLE(entity_id bigint, entity_type character varying, title character varying, summary character varying, rank real)
    LANGUAGE plpgsql
    AS $$
BEGIN
    RETURN QUERY
    SELECT e.entity_id, e.entity_type, e.title, e.summary,
        ts_rank(e.search_vector, plainto_tsquery('english', p_query)) AS rank
    FROM ENTITIES e
    WHERE e.search_vector @@ plainto_tsquery('english', p_query)
      AND (p_entity_type IS NULL OR e.entity_type = p_entity_type)
      AND e.status = 'ACTIVE'
    ORDER BY rank DESC
    LIMIT p_limit;
END;
$$;


--
-- Name: session_cleanup_dormant_agents(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.session_cleanup_dormant_agents() RETURNS integer
    LANGUAGE plpgsql
    AS $$
DECLARE
    v_timeout_min INT;
    v_count INT;
BEGIN
    SELECT config_value::INT INTO v_timeout_min FROM SYSTEM_CONFIG WHERE config_key = 'dormant_timeout_min';
    UPDATE AGENT_REGISTRY SET status = 'DORMANT'
    WHERE status = 'ACTIVE'
      AND last_active_at < CURRENT_TIMESTAMP - (v_timeout_min || ' minutes')::INTERVAL;
    GET DIAGNOSTICS v_count = ROW_COUNT;
    RETURN v_count;
END;
$$;


--
-- Name: session_cleanup_expired(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.session_cleanup_expired() RETURNS integer
    LANGUAGE plpgsql
    AS $$
DECLARE
    v_timeout_min INT;
    v_count INT;
BEGIN
    SELECT config_value::INT INTO v_timeout_min FROM SYSTEM_CONFIG WHERE config_key = 'session_timeout_min';
    UPDATE AGENT_SESSION SET is_active = FALSE
    WHERE is_active = TRUE
      AND last_active_at < CURRENT_TIMESTAMP - (v_timeout_min || ' minutes')::INTERVAL;
    GET DIAGNOSTICS v_count = ROW_COUNT;
    RETURN v_count;
END;
$$;


--
-- Name: spec_manager_create(character varying, text, jsonb, jsonb, character varying, character varying, character varying, bigint, bigint); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.spec_manager_create(p_title character varying, p_content text, p_acceptance_criteria jsonb DEFAULT NULL::jsonb, p_spec_constraints jsonb DEFAULT NULL::jsonb, p_spec_scope character varying DEFAULT NULL::character varying, p_complexity character varying DEFAULT 'MEDIUM'::character varying, p_owned_by_agent character varying DEFAULT NULL::character varying, p_workspace_id bigint DEFAULT NULL::bigint, p_branch_id bigint DEFAULT NULL::bigint) RETURNS bigint
    LANGUAGE plpgsql
    AS $$
DECLARE
    v_entity_id BIGINT;
BEGIN
    INSERT INTO ENTITIES (entity_type, title, content, visibility, importance, owned_by_agent, workspace_id)
    VALUES ('SPEC', p_title, p_content, 'SHARED', 8, p_owned_by_agent, p_workspace_id)
    RETURNING entity_id INTO v_entity_id;
    INSERT INTO SPEC_META (entity_id, acceptance_criteria, spec_constraints, spec_scope, complexity, branch_id)
    VALUES (v_entity_id, p_acceptance_criteria, p_spec_constraints, p_spec_scope, p_complexity, p_branch_id);
    RETURN v_entity_id;
END;
$$;


--
-- Name: spec_manager_link_plan(bigint, bigint, character varying, numeric); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.spec_manager_link_plan(p_spec_id bigint, p_plan_id bigint, p_link_type character varying DEFAULT 'DRIVES'::character varying, p_link_strength numeric DEFAULT 1.0) RETURNS bigint
    LANGUAGE plpgsql
    AS $$
DECLARE
    v_link_id BIGINT;
BEGIN
    INSERT INTO SPEC_PLAN_LINKS (spec_id, plan_id, link_type, link_strength)
    VALUES (p_spec_id, p_plan_id, p_link_type, p_link_strength)
    RETURNING link_id INTO v_link_id;
    RETURN v_link_id;
END;
$$;


--
-- Name: update_updated_at_column(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.update_updated_at_column() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
BEGIN
    NEW.updated_at = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$;


--
-- Name: workspace_manager_add_context(bigint, character varying, character varying, jsonb, bigint, bigint, bigint, character varying); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.workspace_manager_add_context(p_workspace_id bigint, p_agent_id character varying, p_context_type character varying, p_context_data jsonb, p_session_id bigint DEFAULT NULL::bigint, p_parent_context_id bigint DEFAULT NULL::bigint, p_branch_id bigint DEFAULT NULL::bigint, p_visibility character varying DEFAULT 'SHARED'::character varying) RETURNS bigint
    LANGUAGE plpgsql
    AS $$
DECLARE
    v_context_id BIGINT;
BEGIN
    INSERT INTO WORKSPACE_CONTEXT (workspace_id, agent_id, context_type, context_data,
        session_id, parent_context_id, branch_id, visibility)
    VALUES (p_workspace_id, p_agent_id, p_context_type, p_context_data,
        p_session_id, p_parent_context_id, p_branch_id, p_visibility)
    RETURNING context_id INTO v_context_id;
    RETURN v_context_id;
END;
$$;


--
-- Name: workspace_manager_create(character varying, character varying, character varying, character varying, character varying, jsonb); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.workspace_manager_create(p_workspace_name character varying, p_workspace_type character varying DEFAULT 'CONVERSATION'::character varying, p_isolation_mode character varying DEFAULT 'SHARED'::character varying, p_owner_user_id character varying DEFAULT NULL::character varying, p_current_agent_id character varying DEFAULT NULL::character varying, p_metadata jsonb DEFAULT NULL::jsonb) RETURNS bigint
    LANGUAGE plpgsql
    AS $$
DECLARE
    v_workspace_id BIGINT;
BEGIN
    INSERT INTO WORKSPACES (workspace_name, workspace_type, isolation_mode, owner_user_id,
        current_agent_id, metadata)
    VALUES (p_workspace_name, p_workspace_type, p_isolation_mode, p_owner_user_id,
        p_current_agent_id, p_metadata)
    RETURNING workspace_id INTO v_workspace_id;
    RETURN v_workspace_id;
END;
$$;


SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: agent_collaboration; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.agent_collaboration (
    collab_id bigint NOT NULL,
    source_agent_id character varying(64) NOT NULL,
    target_agent_id character varying(64) NOT NULL,
    col_type character varying(64) NOT NULL,
    entity_id bigint,
    context jsonb,
    strength numeric(5,4) DEFAULT 1.0000 NOT NULL,
    status character varying(32) DEFAULT 'ACTIVE'::character varying NOT NULL,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT ck_col_strength CHECK (((strength >= (0)::numeric) AND (strength <= (1)::numeric)))
);


--
-- Name: agent_collaboration_collab_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.agent_collaboration ALTER COLUMN collab_id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.agent_collaboration_collab_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: agent_credentials; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.agent_credentials (
    credential_id bigint NOT NULL,
    agent_id character varying(64) NOT NULL,
    user_id character varying(64) NOT NULL,
    credential_type character varying(32) NOT NULL,
    credential_value text NOT NULL,
    scope jsonb NOT NULL,
    expires_at timestamp without time zone,
    is_active boolean DEFAULT true NOT NULL,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT ck_ac_active CHECK ((is_active = ANY (ARRAY[true, false]))),
    CONSTRAINT ck_ac_type CHECK (((credential_type)::text = ANY (ARRAY[('ACCESS_TOKEN'::character varying)::text, ('SESSION_KEY'::character varying)::text, ('PASSWORD_HASH'::character varying)::text])))
);


--
-- Name: agent_credentials_credential_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.agent_credentials ALTER COLUMN credential_id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.agent_credentials_credential_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: agent_permission_log; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.agent_permission_log (
    log_id bigint NOT NULL,
    agent_id character varying(64) NOT NULL,
    action character varying(32) NOT NULL,
    target_type character varying(64) NOT NULL,
    target_id character varying(64) NOT NULL,
    details jsonb,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT ck_apl_action CHECK (((action)::text = ANY (ARRAY[('GRANT'::character varying)::text, ('REVOKE'::character varying)::text, ('DENY'::character varying)::text])))
);


--
-- Name: agent_permission_log_log_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.agent_permission_log ALTER COLUMN log_id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.agent_permission_log_log_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: agent_registry; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.agent_registry (
    agent_id character varying(64) NOT NULL,
    agent_name character varying(256) NOT NULL,
    agent_type character varying(64),
    capabilities jsonb,
    config jsonb,
    status character varying(32) DEFAULT 'ACTIVE'::character varying NOT NULL,
    created_by_agent_id character varying(64),
    agent_role character varying(32) DEFAULT 'WORKER'::character varying NOT NULL,
    current_user_id character varying(64),
    portal_node_id character varying(128),
    pool_config jsonb,
    last_active_at timestamp without time zone,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    description text,
    wm_entity_id bigint,
    last_seen_at timestamp without time zone,
    CONSTRAINT ck_ar_role CHECK (((agent_role)::text = ANY (ARRAY[('WORKER'::character varying)::text, ('COORDINATOR'::character varying)::text, ('SYSTEM'::character varying)::text]))),
    CONSTRAINT ck_ar_status CHECK (((status)::text = ANY (ARRAY[('ACTIVE'::character varying)::text, ('INACTIVE'::character varying)::text, ('SUSPENDED'::character varying)::text, ('DECOMMISSIONED'::character varying)::text, ('DORMANT'::character varying)::text, ('POOL'::character varying)::text])))
);

CREATE INDEX idx_ar_portal_node ON public.agent_registry(portal_node_id, status);


--
-- Name: agent_session; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.agent_session (
    session_id bigint NOT NULL,
    agent_id character varying(64) NOT NULL,
    owner_user_id character varying(64),
    workspace_id bigint,
    predecessor_session_id bigint,
    branch_id bigint,
    is_active boolean DEFAULT true NOT NULL,
    context jsonb,
    last_active_at timestamp without time zone,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT ck_as_is_active CHECK ((is_active = ANY (ARRAY[true, false])))
)
PARTITION BY LIST (is_active);


--
-- Name: agent_session_active; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.agent_session_active (
    session_id bigint CONSTRAINT agent_session_session_id_not_null NOT NULL,
    agent_id character varying(64) CONSTRAINT agent_session_agent_id_not_null NOT NULL,
    owner_user_id character varying(64),
    workspace_id bigint,
    predecessor_session_id bigint,
    branch_id bigint,
    is_active boolean DEFAULT true CONSTRAINT agent_session_is_active_not_null NOT NULL,
    context jsonb,
    last_active_at timestamp without time zone,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP CONSTRAINT agent_session_created_at_not_null NOT NULL,
    CONSTRAINT ck_as_is_active CHECK ((is_active = ANY (ARRAY[true, false])))
);


--
-- Name: agent_session_inactive; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.agent_session_inactive (
    session_id bigint CONSTRAINT agent_session_session_id_not_null NOT NULL,
    agent_id character varying(64) CONSTRAINT agent_session_agent_id_not_null NOT NULL,
    owner_user_id character varying(64),
    workspace_id bigint,
    predecessor_session_id bigint,
    branch_id bigint,
    is_active boolean DEFAULT true CONSTRAINT agent_session_is_active_not_null NOT NULL,
    context jsonb,
    last_active_at timestamp without time zone,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP CONSTRAINT agent_session_created_at_not_null NOT NULL,
    CONSTRAINT ck_as_is_active CHECK ((is_active = ANY (ARRAY[true, false])))
);


--
-- Name: agent_session_session_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.agent_session ALTER COLUMN session_id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.agent_session_session_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: branch_merge_log; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.branch_merge_log (
    log_id bigint NOT NULL,
    source_branch_id bigint NOT NULL,
    target_branch_id bigint NOT NULL,
    merge_status character varying(32) DEFAULT 'PENDING'::character varying NOT NULL,
    conflicts_json jsonb,
    merged_at timestamp without time zone,
    merged_by_agent character varying(64),
    CONSTRAINT ck_bml_status CHECK (((merge_status)::text = ANY (ARRAY[('PENDING'::character varying)::text, ('SUCCESS'::character varying)::text, ('PARTIAL'::character varying)::text, ('CONFLICT'::character varying)::text, ('ABORTED'::character varying)::text])))
);


--
-- Name: branch_merge_log_log_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.branch_merge_log ALTER COLUMN log_id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.branch_merge_log_log_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: collab_group_members; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.collab_group_members (
    member_id bigint NOT NULL,
    group_id bigint NOT NULL,
    agent_id character varying(64) NOT NULL,
    role character varying(32) DEFAULT 'MEMBER'::character varying NOT NULL,
    personal_workspace_id bigint,
    branch_id bigint,
    joined_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    status character varying(16) DEFAULT 'ACTIVE'::character varying NOT NULL,
    CONSTRAINT ck_cgm_role CHECK (((role)::text = ANY (ARRAY[('LEAD'::character varying)::text, ('MEMBER'::character varying)::text, ('OBSERVER'::character varying)::text, ('CONTRIBUTOR'::character varying)::text]))),
    CONSTRAINT ck_cgm_status CHECK (((status)::text = ANY (ARRAY[('ACTIVE'::character varying)::text, ('LEFT'::character varying)::text, ('REMOVED'::character varying)::text])))
);


--
-- Name: collab_group_members_member_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.collab_group_members ALTER COLUMN member_id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.collab_group_members_member_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: collab_groups; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.collab_groups (
    group_id bigint NOT NULL,
    group_name character varying(256) NOT NULL,
    group_type character varying(32) DEFAULT 'PROJECT'::character varying NOT NULL,
    description text,
    workspace_id bigint,
    coordinator_agent_id character varying(64),
    sharing_policy character varying(32) DEFAULT 'OPEN'::character varying NOT NULL,
    branch_id bigint,
    spec_id bigint,
    status character varying(32) DEFAULT 'ACTIVE'::character varying NOT NULL,
    metadata jsonb,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT ck_cg_policy CHECK (((sharing_policy)::text = ANY (ARRAY[('OPEN'::character varying)::text, ('MODERATED'::character varying)::text, ('RESTRICTED'::character varying)::text]))),
    CONSTRAINT ck_cg_status CHECK (((status)::text = ANY (ARRAY[('ACTIVE'::character varying)::text, ('PAUSED'::character varying)::text, ('ARCHIVED'::character varying)::text]))),
    CONSTRAINT ck_cg_type CHECK (((group_type)::text = ANY (ARRAY[('PROJECT'::character varying)::text, ('TEAM'::character varying)::text, ('AD_HOC'::character varying)::text, ('PIPELINE'::character varying)::text])))
);


--
-- Name: collab_groups_group_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.collab_groups ALTER COLUMN group_id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.collab_groups_group_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: compliance_log; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.compliance_log (
    log_id bigint NOT NULL,
    event_type character varying(64) NOT NULL,
    severity character varying(16) DEFAULT 'INFO'::character varying NOT NULL,
    actor_id character varying(64),
    actor_type character varying(32) DEFAULT 'SYSTEM'::character varying,
    target_type character varying(64),
    target_id character varying(128),
    description text,
    metadata jsonb,
    policy_violation boolean DEFAULT false NOT NULL,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT ck_cl_severity CHECK (((severity)::text = ANY ((ARRAY['INFO'::character varying, 'WARNING'::character varying, 'ERROR'::character varying, 'CRITICAL'::character varying])::text[])))
);


--
-- Name: compliance_log_log_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.compliance_log ALTER COLUMN log_id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.compliance_log_log_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: context_branches; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.context_branches (
    branch_id bigint NOT NULL,
    workspace_id bigint NOT NULL,
    parent_branch_id bigint,
    branch_name character varying(256) NOT NULL,
    branch_type character varying(32) DEFAULT 'FORK'::character varying NOT NULL,
    status character varying(32) DEFAULT 'ACTIVE'::character varying NOT NULL,
    source_context_id bigint,
    agent_id character varying(64),
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    merged_at timestamp without time zone,
    abandoned_at timestamp without time zone,
    description text,
    is_lesson boolean DEFAULT false NOT NULL,
    lesson_tags jsonb,
    CONSTRAINT ck_cb_status CHECK (((status)::text = ANY (ARRAY[('ACTIVE'::character varying)::text, ('MERGED'::character varying)::text, ('ABANDONED'::character varying)::text, ('PAUSED'::character varying)::text]))),
    CONSTRAINT ck_cb_type CHECK (((branch_type)::text = ANY (ARRAY[('EXPLORATION'::character varying)::text, ('ROLLBACK'::character varying)::text, ('HANDOFF'::character varying)::text, ('PARALLEL'::character varying)::text, ('FORK'::character varying)::text])))
);


--
-- Name: context_branches_branch_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.context_branches ALTER COLUMN branch_id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.context_branches_branch_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: entities; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.entities (
    entity_id bigint NOT NULL,
    entity_type character varying(32) NOT NULL,
    title character varying(512) NOT NULL,
    content text,
    summary character varying(2000),
    category character varying(64),
    status character varying(32) DEFAULT 'ACTIVE'::character varying NOT NULL,
    importance numeric(3,1) DEFAULT 5 NOT NULL,
    owned_by_agent character varying(64),
    source_agent character varying(64),
    visibility character varying(16) DEFAULT 'SHARED'::character varying NOT NULL,
    workspace_id bigint,
    branch_id bigint,
    retrieval_count integer DEFAULT 0 NOT NULL,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    expires_at timestamp without time zone,
    search_vector tsvector,
    CONSTRAINT ck_entities_importance CHECK (((importance >= (1)::numeric) AND (importance <= (10)::numeric))),
    CONSTRAINT ck_entities_status CHECK (((status)::text = ANY (ARRAY[('ACTIVE'::character varying)::text, ('ARCHIVED'::character varying)::text, ('DELETED'::character varying)::text, ('DRAFT'::character varying)::text]))),
    CONSTRAINT ck_entities_type CHECK (((entity_type)::text = ANY (ARRAY[('MEMORY'::character varying)::text, ('KNOWLEDGE'::character varying)::text, ('TASK_OUTPUT'::character varying)::text, ('EXPERIENCE'::character varying)::text, ('HARNESS_TEMPLATE'::character varying)::text, ('SPEC'::character varying)::text, ('SKILL'::character varying)::text, ('OTHER'::character varying)::text]))),
    CONSTRAINT ck_entities_visibility CHECK (((visibility)::text = ANY (ARRAY[('PRIVATE'::character varying)::text, ('SHARED'::character varying)::text, ('PUBLIC'::character varying)::text])))
)
PARTITION BY LIST (entity_type);


--
-- Name: entities_default; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.entities_default (
    entity_id bigint CONSTRAINT entities_entity_id_not_null NOT NULL,
    entity_type character varying(32) CONSTRAINT entities_entity_type_not_null NOT NULL,
    title character varying(512) CONSTRAINT entities_title_not_null NOT NULL,
    content text,
    summary character varying(2000),
    category character varying(64),
    status character varying(32) DEFAULT 'ACTIVE'::character varying CONSTRAINT entities_status_not_null NOT NULL,
    importance numeric(3,1) DEFAULT 5 CONSTRAINT entities_importance_not_null NOT NULL,
    owned_by_agent character varying(64),
    source_agent character varying(64),
    visibility character varying(16) DEFAULT 'SHARED'::character varying CONSTRAINT entities_visibility_not_null NOT NULL,
    workspace_id bigint,
    branch_id bigint,
    retrieval_count integer DEFAULT 0 CONSTRAINT entities_retrieval_count_not_null NOT NULL,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP CONSTRAINT entities_created_at_not_null NOT NULL,
    updated_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP CONSTRAINT entities_updated_at_not_null NOT NULL,
    expires_at timestamp without time zone,
    search_vector tsvector,
    CONSTRAINT ck_entities_importance CHECK (((importance >= (1)::numeric) AND (importance <= (10)::numeric))),
    CONSTRAINT ck_entities_status CHECK (((status)::text = ANY (ARRAY[('ACTIVE'::character varying)::text, ('ARCHIVED'::character varying)::text, ('DELETED'::character varying)::text, ('DRAFT'::character varying)::text]))),
    CONSTRAINT ck_entities_type CHECK (((entity_type)::text = ANY (ARRAY[('MEMORY'::character varying)::text, ('KNOWLEDGE'::character varying)::text, ('TASK_OUTPUT'::character varying)::text, ('EXPERIENCE'::character varying)::text, ('HARNESS_TEMPLATE'::character varying)::text, ('SPEC'::character varying)::text, ('SKILL'::character varying)::text, ('OTHER'::character varying)::text]))),
    CONSTRAINT ck_entities_visibility CHECK (((visibility)::text = ANY (ARRAY[('PRIVATE'::character varying)::text, ('SHARED'::character varying)::text, ('PUBLIC'::character varying)::text])))
);


--
-- Name: entities_entity_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.entities ALTER COLUMN entity_id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.entities_entity_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: entities_experience; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.entities_experience (
    entity_id bigint CONSTRAINT entities_entity_id_not_null NOT NULL,
    entity_type character varying(32) CONSTRAINT entities_entity_type_not_null NOT NULL,
    title character varying(512) CONSTRAINT entities_title_not_null NOT NULL,
    content text,
    summary character varying(2000),
    category character varying(64),
    status character varying(32) DEFAULT 'ACTIVE'::character varying CONSTRAINT entities_status_not_null NOT NULL,
    importance numeric(3,1) DEFAULT 5 CONSTRAINT entities_importance_not_null NOT NULL,
    owned_by_agent character varying(64),
    source_agent character varying(64),
    visibility character varying(16) DEFAULT 'SHARED'::character varying CONSTRAINT entities_visibility_not_null NOT NULL,
    workspace_id bigint,
    branch_id bigint,
    retrieval_count integer DEFAULT 0 CONSTRAINT entities_retrieval_count_not_null NOT NULL,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP CONSTRAINT entities_created_at_not_null NOT NULL,
    updated_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP CONSTRAINT entities_updated_at_not_null NOT NULL,
    expires_at timestamp without time zone,
    search_vector tsvector,
    CONSTRAINT ck_entities_importance CHECK (((importance >= (1)::numeric) AND (importance <= (10)::numeric))),
    CONSTRAINT ck_entities_status CHECK (((status)::text = ANY (ARRAY[('ACTIVE'::character varying)::text, ('ARCHIVED'::character varying)::text, ('DELETED'::character varying)::text, ('DRAFT'::character varying)::text]))),
    CONSTRAINT ck_entities_type CHECK (((entity_type)::text = ANY (ARRAY[('MEMORY'::character varying)::text, ('KNOWLEDGE'::character varying)::text, ('TASK_OUTPUT'::character varying)::text, ('EXPERIENCE'::character varying)::text, ('HARNESS_TEMPLATE'::character varying)::text, ('SPEC'::character varying)::text, ('SKILL'::character varying)::text, ('OTHER'::character varying)::text]))),
    CONSTRAINT ck_entities_visibility CHECK (((visibility)::text = ANY (ARRAY[('PRIVATE'::character varying)::text, ('SHARED'::character varying)::text, ('PUBLIC'::character varying)::text])))
);


--
-- Name: entities_harness_template; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.entities_harness_template (
    entity_id bigint CONSTRAINT entities_entity_id_not_null NOT NULL,
    entity_type character varying(32) CONSTRAINT entities_entity_type_not_null NOT NULL,
    title character varying(512) CONSTRAINT entities_title_not_null NOT NULL,
    content text,
    summary character varying(2000),
    category character varying(64),
    status character varying(32) DEFAULT 'ACTIVE'::character varying CONSTRAINT entities_status_not_null NOT NULL,
    importance numeric(3,1) DEFAULT 5 CONSTRAINT entities_importance_not_null NOT NULL,
    owned_by_agent character varying(64),
    source_agent character varying(64),
    visibility character varying(16) DEFAULT 'SHARED'::character varying CONSTRAINT entities_visibility_not_null NOT NULL,
    workspace_id bigint,
    branch_id bigint,
    retrieval_count integer DEFAULT 0 CONSTRAINT entities_retrieval_count_not_null NOT NULL,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP CONSTRAINT entities_created_at_not_null NOT NULL,
    updated_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP CONSTRAINT entities_updated_at_not_null NOT NULL,
    expires_at timestamp without time zone,
    search_vector tsvector,
    CONSTRAINT ck_entities_importance CHECK (((importance >= (1)::numeric) AND (importance <= (10)::numeric))),
    CONSTRAINT ck_entities_status CHECK (((status)::text = ANY (ARRAY[('ACTIVE'::character varying)::text, ('ARCHIVED'::character varying)::text, ('DELETED'::character varying)::text, ('DRAFT'::character varying)::text]))),
    CONSTRAINT ck_entities_type CHECK (((entity_type)::text = ANY (ARRAY[('MEMORY'::character varying)::text, ('KNOWLEDGE'::character varying)::text, ('TASK_OUTPUT'::character varying)::text, ('EXPERIENCE'::character varying)::text, ('HARNESS_TEMPLATE'::character varying)::text, ('SPEC'::character varying)::text, ('SKILL'::character varying)::text, ('OTHER'::character varying)::text]))),
    CONSTRAINT ck_entities_visibility CHECK (((visibility)::text = ANY (ARRAY[('PRIVATE'::character varying)::text, ('SHARED'::character varying)::text, ('PUBLIC'::character varying)::text])))
);


--
-- Name: entities_knowledge; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.entities_knowledge (
    entity_id bigint CONSTRAINT entities_entity_id_not_null NOT NULL,
    entity_type character varying(32) CONSTRAINT entities_entity_type_not_null NOT NULL,
    title character varying(512) CONSTRAINT entities_title_not_null NOT NULL,
    content text,
    summary character varying(2000),
    category character varying(64),
    status character varying(32) DEFAULT 'ACTIVE'::character varying CONSTRAINT entities_status_not_null NOT NULL,
    importance numeric(3,1) DEFAULT 5 CONSTRAINT entities_importance_not_null NOT NULL,
    owned_by_agent character varying(64),
    source_agent character varying(64),
    visibility character varying(16) DEFAULT 'SHARED'::character varying CONSTRAINT entities_visibility_not_null NOT NULL,
    workspace_id bigint,
    branch_id bigint,
    retrieval_count integer DEFAULT 0 CONSTRAINT entities_retrieval_count_not_null NOT NULL,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP CONSTRAINT entities_created_at_not_null NOT NULL,
    updated_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP CONSTRAINT entities_updated_at_not_null NOT NULL,
    expires_at timestamp without time zone,
    search_vector tsvector,
    CONSTRAINT ck_entities_importance CHECK (((importance >= (1)::numeric) AND (importance <= (10)::numeric))),
    CONSTRAINT ck_entities_status CHECK (((status)::text = ANY (ARRAY[('ACTIVE'::character varying)::text, ('ARCHIVED'::character varying)::text, ('DELETED'::character varying)::text, ('DRAFT'::character varying)::text]))),
    CONSTRAINT ck_entities_type CHECK (((entity_type)::text = ANY (ARRAY[('MEMORY'::character varying)::text, ('KNOWLEDGE'::character varying)::text, ('TASK_OUTPUT'::character varying)::text, ('EXPERIENCE'::character varying)::text, ('HARNESS_TEMPLATE'::character varying)::text, ('SPEC'::character varying)::text, ('SKILL'::character varying)::text, ('OTHER'::character varying)::text]))),
    CONSTRAINT ck_entities_visibility CHECK (((visibility)::text = ANY (ARRAY[('PRIVATE'::character varying)::text, ('SHARED'::character varying)::text, ('PUBLIC'::character varying)::text])))
);


--
-- Name: entities_memory; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.entities_memory (
    entity_id bigint CONSTRAINT entities_entity_id_not_null NOT NULL,
    entity_type character varying(32) CONSTRAINT entities_entity_type_not_null NOT NULL,
    title character varying(512) CONSTRAINT entities_title_not_null NOT NULL,
    content text,
    summary character varying(2000),
    category character varying(64),
    status character varying(32) DEFAULT 'ACTIVE'::character varying CONSTRAINT entities_status_not_null NOT NULL,
    importance numeric(3,1) DEFAULT 5 CONSTRAINT entities_importance_not_null NOT NULL,
    owned_by_agent character varying(64),
    source_agent character varying(64),
    visibility character varying(16) DEFAULT 'SHARED'::character varying CONSTRAINT entities_visibility_not_null NOT NULL,
    workspace_id bigint,
    branch_id bigint,
    retrieval_count integer DEFAULT 0 CONSTRAINT entities_retrieval_count_not_null NOT NULL,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP CONSTRAINT entities_created_at_not_null NOT NULL,
    updated_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP CONSTRAINT entities_updated_at_not_null NOT NULL,
    expires_at timestamp without time zone,
    search_vector tsvector,
    CONSTRAINT ck_entities_importance CHECK (((importance >= (1)::numeric) AND (importance <= (10)::numeric))),
    CONSTRAINT ck_entities_status CHECK (((status)::text = ANY (ARRAY[('ACTIVE'::character varying)::text, ('ARCHIVED'::character varying)::text, ('DELETED'::character varying)::text, ('DRAFT'::character varying)::text]))),
    CONSTRAINT ck_entities_type CHECK (((entity_type)::text = ANY (ARRAY[('MEMORY'::character varying)::text, ('KNOWLEDGE'::character varying)::text, ('TASK_OUTPUT'::character varying)::text, ('EXPERIENCE'::character varying)::text, ('HARNESS_TEMPLATE'::character varying)::text, ('SPEC'::character varying)::text, ('SKILL'::character varying)::text, ('OTHER'::character varying)::text]))),
    CONSTRAINT ck_entities_visibility CHECK (((visibility)::text = ANY (ARRAY[('PRIVATE'::character varying)::text, ('SHARED'::character varying)::text, ('PUBLIC'::character varying)::text])))
);


--
-- Name: entities_other; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.entities_other (
    entity_id bigint CONSTRAINT entities_entity_id_not_null NOT NULL,
    entity_type character varying(32) CONSTRAINT entities_entity_type_not_null NOT NULL,
    title character varying(512) CONSTRAINT entities_title_not_null NOT NULL,
    content text,
    summary character varying(2000),
    category character varying(64),
    status character varying(32) DEFAULT 'ACTIVE'::character varying CONSTRAINT entities_status_not_null NOT NULL,
    importance numeric(3,1) DEFAULT 5 CONSTRAINT entities_importance_not_null NOT NULL,
    owned_by_agent character varying(64),
    source_agent character varying(64),
    visibility character varying(16) DEFAULT 'SHARED'::character varying CONSTRAINT entities_visibility_not_null NOT NULL,
    workspace_id bigint,
    branch_id bigint,
    retrieval_count integer DEFAULT 0 CONSTRAINT entities_retrieval_count_not_null NOT NULL,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP CONSTRAINT entities_created_at_not_null NOT NULL,
    updated_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP CONSTRAINT entities_updated_at_not_null NOT NULL,
    expires_at timestamp without time zone,
    search_vector tsvector,
    CONSTRAINT ck_entities_importance CHECK (((importance >= (1)::numeric) AND (importance <= (10)::numeric))),
    CONSTRAINT ck_entities_status CHECK (((status)::text = ANY (ARRAY[('ACTIVE'::character varying)::text, ('ARCHIVED'::character varying)::text, ('DELETED'::character varying)::text, ('DRAFT'::character varying)::text]))),
    CONSTRAINT ck_entities_type CHECK (((entity_type)::text = ANY (ARRAY[('MEMORY'::character varying)::text, ('KNOWLEDGE'::character varying)::text, ('TASK_OUTPUT'::character varying)::text, ('EXPERIENCE'::character varying)::text, ('HARNESS_TEMPLATE'::character varying)::text, ('SPEC'::character varying)::text, ('SKILL'::character varying)::text, ('OTHER'::character varying)::text]))),
    CONSTRAINT ck_entities_visibility CHECK (((visibility)::text = ANY (ARRAY[('PRIVATE'::character varying)::text, ('SHARED'::character varying)::text, ('PUBLIC'::character varying)::text])))
);


--
-- Name: entities_skill; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.entities_skill (
    entity_id bigint CONSTRAINT entities_entity_id_not_null NOT NULL,
    entity_type character varying(32) CONSTRAINT entities_entity_type_not_null NOT NULL,
    title character varying(512) CONSTRAINT entities_title_not_null NOT NULL,
    content text,
    summary character varying(2000),
    category character varying(64),
    status character varying(32) DEFAULT 'ACTIVE'::character varying CONSTRAINT entities_status_not_null NOT NULL,
    importance numeric(3,1) DEFAULT 5 CONSTRAINT entities_importance_not_null NOT NULL,
    owned_by_agent character varying(64),
    source_agent character varying(64),
    visibility character varying(16) DEFAULT 'SHARED'::character varying CONSTRAINT entities_visibility_not_null NOT NULL,
    workspace_id bigint,
    branch_id bigint,
    retrieval_count integer DEFAULT 0 CONSTRAINT entities_retrieval_count_not_null NOT NULL,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP CONSTRAINT entities_created_at_not_null NOT NULL,
    updated_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP CONSTRAINT entities_updated_at_not_null NOT NULL,
    expires_at timestamp without time zone,
    search_vector tsvector,
    CONSTRAINT ck_entities_importance CHECK (((importance >= (1)::numeric) AND (importance <= (10)::numeric))),
    CONSTRAINT ck_entities_status CHECK (((status)::text = ANY (ARRAY[('ACTIVE'::character varying)::text, ('ARCHIVED'::character varying)::text, ('DELETED'::character varying)::text, ('DRAFT'::character varying)::text]))),
    CONSTRAINT ck_entities_type CHECK (((entity_type)::text = ANY (ARRAY[('MEMORY'::character varying)::text, ('KNOWLEDGE'::character varying)::text, ('TASK_OUTPUT'::character varying)::text, ('EXPERIENCE'::character varying)::text, ('HARNESS_TEMPLATE'::character varying)::text, ('SPEC'::character varying)::text, ('SKILL'::character varying)::text, ('OTHER'::character varying)::text]))),
    CONSTRAINT ck_entities_visibility CHECK (((visibility)::text = ANY (ARRAY[('PRIVATE'::character varying)::text, ('SHARED'::character varying)::text, ('PUBLIC'::character varying)::text])))
);


--
-- Name: entities_spec; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.entities_spec (
    entity_id bigint CONSTRAINT entities_entity_id_not_null NOT NULL,
    entity_type character varying(32) CONSTRAINT entities_entity_type_not_null NOT NULL,
    title character varying(512) CONSTRAINT entities_title_not_null NOT NULL,
    content text,
    summary character varying(2000),
    category character varying(64),
    status character varying(32) DEFAULT 'ACTIVE'::character varying CONSTRAINT entities_status_not_null NOT NULL,
    importance numeric(3,1) DEFAULT 5 CONSTRAINT entities_importance_not_null NOT NULL,
    owned_by_agent character varying(64),
    source_agent character varying(64),
    visibility character varying(16) DEFAULT 'SHARED'::character varying CONSTRAINT entities_visibility_not_null NOT NULL,
    workspace_id bigint,
    branch_id bigint,
    retrieval_count integer DEFAULT 0 CONSTRAINT entities_retrieval_count_not_null NOT NULL,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP CONSTRAINT entities_created_at_not_null NOT NULL,
    updated_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP CONSTRAINT entities_updated_at_not_null NOT NULL,
    expires_at timestamp without time zone,
    search_vector tsvector,
    CONSTRAINT ck_entities_importance CHECK (((importance >= (1)::numeric) AND (importance <= (10)::numeric))),
    CONSTRAINT ck_entities_status CHECK (((status)::text = ANY (ARRAY[('ACTIVE'::character varying)::text, ('ARCHIVED'::character varying)::text, ('DELETED'::character varying)::text, ('DRAFT'::character varying)::text]))),
    CONSTRAINT ck_entities_type CHECK (((entity_type)::text = ANY (ARRAY[('MEMORY'::character varying)::text, ('KNOWLEDGE'::character varying)::text, ('TASK_OUTPUT'::character varying)::text, ('EXPERIENCE'::character varying)::text, ('HARNESS_TEMPLATE'::character varying)::text, ('SPEC'::character varying)::text, ('SKILL'::character varying)::text, ('OTHER'::character varying)::text]))),
    CONSTRAINT ck_entities_visibility CHECK (((visibility)::text = ANY (ARRAY[('PRIVATE'::character varying)::text, ('SHARED'::character varying)::text, ('PUBLIC'::character varying)::text])))
);


--
-- Name: entities_task_output; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.entities_task_output (
    entity_id bigint CONSTRAINT entities_entity_id_not_null NOT NULL,
    entity_type character varying(32) CONSTRAINT entities_entity_type_not_null NOT NULL,
    title character varying(512) CONSTRAINT entities_title_not_null NOT NULL,
    content text,
    summary character varying(2000),
    category character varying(64),
    status character varying(32) DEFAULT 'ACTIVE'::character varying CONSTRAINT entities_status_not_null NOT NULL,
    importance numeric(3,1) DEFAULT 5 CONSTRAINT entities_importance_not_null NOT NULL,
    owned_by_agent character varying(64),
    source_agent character varying(64),
    visibility character varying(16) DEFAULT 'SHARED'::character varying CONSTRAINT entities_visibility_not_null NOT NULL,
    workspace_id bigint,
    branch_id bigint,
    retrieval_count integer DEFAULT 0 CONSTRAINT entities_retrieval_count_not_null NOT NULL,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP CONSTRAINT entities_created_at_not_null NOT NULL,
    updated_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP CONSTRAINT entities_updated_at_not_null NOT NULL,
    expires_at timestamp without time zone,
    search_vector tsvector,
    CONSTRAINT ck_entities_importance CHECK (((importance >= (1)::numeric) AND (importance <= (10)::numeric))),
    CONSTRAINT ck_entities_status CHECK (((status)::text = ANY (ARRAY[('ACTIVE'::character varying)::text, ('ARCHIVED'::character varying)::text, ('DELETED'::character varying)::text, ('DRAFT'::character varying)::text]))),
    CONSTRAINT ck_entities_type CHECK (((entity_type)::text = ANY (ARRAY[('MEMORY'::character varying)::text, ('KNOWLEDGE'::character varying)::text, ('TASK_OUTPUT'::character varying)::text, ('EXPERIENCE'::character varying)::text, ('HARNESS_TEMPLATE'::character varying)::text, ('SPEC'::character varying)::text, ('SKILL'::character varying)::text, ('OTHER'::character varying)::text]))),
    CONSTRAINT ck_entities_visibility CHECK (((visibility)::text = ANY (ARRAY[('PRIVATE'::character varying)::text, ('SHARED'::character varying)::text, ('PUBLIC'::character varying)::text])))
);


--
-- Name: entity_access_audit; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.entity_access_audit (
    audit_id bigint NOT NULL,
    entity_id bigint NOT NULL,
    entity_type character varying(32) NOT NULL,
    accessor_id character varying(64) NOT NULL,
    accessor_type character varying(32) DEFAULT 'AGENT'::character varying NOT NULL,
    access_type character varying(32) NOT NULL,
    access_result character varying(16) DEFAULT 'GRANTED'::character varying NOT NULL,
    access_context jsonb,
    ip_address character varying(45),
    user_agent character varying(512),
    accessed_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


--
-- Name: entity_access_audit_audit_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.entity_access_audit ALTER COLUMN audit_id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.entity_access_audit_audit_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: entity_access_log; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.entity_access_log (
    log_id bigint NOT NULL,
    entity_id bigint NOT NULL,
    entity_type character varying(32) NOT NULL,
    agent_id character varying(64) NOT NULL,
    access_type character varying(32) NOT NULL,
    session_id bigint,
    context jsonb,
    access_time timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT ck_eal_access_type CHECK (((access_type)::text = ANY (ARRAY[('READ'::character varying)::text, ('WRITE'::character varying)::text, ('DELETE'::character varying)::text, ('SEARCH'::character varying)::text, ('EMBED'::character varying)::text])))
)
PARTITION BY RANGE (access_time);


--
-- Name: entity_access_log_202605; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.entity_access_log_202605 (
    log_id bigint CONSTRAINT entity_access_log_log_id_not_null NOT NULL,
    entity_id bigint CONSTRAINT entity_access_log_entity_id_not_null NOT NULL,
    entity_type character varying(32) CONSTRAINT entity_access_log_entity_type_not_null NOT NULL,
    agent_id character varying(64) CONSTRAINT entity_access_log_agent_id_not_null NOT NULL,
    access_type character varying(32) CONSTRAINT entity_access_log_access_type_not_null NOT NULL,
    session_id bigint,
    context jsonb,
    access_time timestamp without time zone DEFAULT CURRENT_TIMESTAMP CONSTRAINT entity_access_log_access_time_not_null NOT NULL,
    CONSTRAINT ck_eal_access_type CHECK (((access_type)::text = ANY (ARRAY[('READ'::character varying)::text, ('WRITE'::character varying)::text, ('DELETE'::character varying)::text, ('SEARCH'::character varying)::text, ('EMBED'::character varying)::text])))
);


--
-- Name: entity_access_log_202606; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.entity_access_log_202606 (
    log_id bigint CONSTRAINT entity_access_log_log_id_not_null NOT NULL,
    entity_id bigint CONSTRAINT entity_access_log_entity_id_not_null NOT NULL,
    entity_type character varying(32) CONSTRAINT entity_access_log_entity_type_not_null NOT NULL,
    agent_id character varying(64) CONSTRAINT entity_access_log_agent_id_not_null NOT NULL,
    access_type character varying(32) CONSTRAINT entity_access_log_access_type_not_null NOT NULL,
    session_id bigint,
    context jsonb,
    access_time timestamp without time zone DEFAULT CURRENT_TIMESTAMP CONSTRAINT entity_access_log_access_time_not_null NOT NULL,
    CONSTRAINT ck_eal_access_type CHECK (((access_type)::text = ANY (ARRAY[('READ'::character varying)::text, ('WRITE'::character varying)::text, ('DELETE'::character varying)::text, ('SEARCH'::character varying)::text, ('EMBED'::character varying)::text])))
);


--
-- Name: entity_access_log_log_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.entity_access_log ALTER COLUMN log_id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.entity_access_log_log_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: entity_access_log_max; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.entity_access_log_max (
    log_id bigint CONSTRAINT entity_access_log_log_id_not_null NOT NULL,
    entity_id bigint CONSTRAINT entity_access_log_entity_id_not_null NOT NULL,
    entity_type character varying(32) CONSTRAINT entity_access_log_entity_type_not_null NOT NULL,
    agent_id character varying(64) CONSTRAINT entity_access_log_agent_id_not_null NOT NULL,
    access_type character varying(32) CONSTRAINT entity_access_log_access_type_not_null NOT NULL,
    session_id bigint,
    context jsonb,
    access_time timestamp without time zone DEFAULT CURRENT_TIMESTAMP CONSTRAINT entity_access_log_access_time_not_null NOT NULL,
    CONSTRAINT ck_eal_access_type CHECK (((access_type)::text = ANY (ARRAY[('READ'::character varying)::text, ('WRITE'::character varying)::text, ('DELETE'::character varying)::text, ('SEARCH'::character varying)::text, ('EMBED'::character varying)::text])))
);


--
-- Name: entity_edges; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.entity_edges (
    edge_id bigint NOT NULL,
    source_id bigint NOT NULL,
    source_type character varying(32) NOT NULL,
    target_id bigint NOT NULL,
    target_type character varying(32),
    edge_type character varying(64) NOT NULL,
    strength numeric(5,4) DEFAULT 1.0000 NOT NULL,
    confidence numeric(5,4) DEFAULT 1.0000 NOT NULL,
    metadata jsonb,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT ck_edge_confidence CHECK (((confidence >= (0)::numeric) AND (confidence <= (1)::numeric))),
    CONSTRAINT ck_edge_strength CHECK (((strength >= (0)::numeric) AND (strength <= (1)::numeric)))
);


--
-- Name: entity_edges_edge_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.entity_edges ALTER COLUMN edge_id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.entity_edges_edge_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: entity_embeddings; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.entity_embeddings (
    entity_id bigint NOT NULL,
    entity_type character varying(32) NOT NULL,
    embedding public.vector(1024) NOT NULL,
    embedding_model character varying(128),
    embedding_dim integer NOT NULL,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


--
-- Name: entity_tags; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.entity_tags (
    entity_id bigint NOT NULL,
    entity_type character varying(32) NOT NULL,
    tag_id bigint NOT NULL
);


--
-- Name: harness_meta; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.harness_meta (
    entity_id bigint NOT NULL,
    entity_type character varying(32) DEFAULT 'HARNESS_TEMPLATE'::character varying NOT NULL,
    template_version character varying(32) NOT NULL,
    input_schema jsonb,
    output_schema jsonb,
    execution_mode character varying(32) DEFAULT 'SEQUENTIAL'::character varying NOT NULL,
    CONSTRAINT ck_hm_entity_type CHECK (((entity_type)::text = 'HARNESS_TEMPLATE'::text)),
    CONSTRAINT ck_hm_exec_mode CHECK (((execution_mode)::text = ANY (ARRAY[('SEQUENTIAL'::character varying)::text, ('PARALLEL'::character varying)::text, ('CONDITIONAL'::character varying)::text])))
);


--
-- Name: knowledge_meta; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.knowledge_meta (
    entity_id bigint NOT NULL,
    entity_type character varying(32) DEFAULT 'KNOWLEDGE'::character varying NOT NULL,
    domain character varying(128),
    topic character varying(256),
    difficulty character varying(16) DEFAULT 'INTERMEDIATE'::character varying NOT NULL,
    review_count integer DEFAULT 0 NOT NULL,
    last_reviewed timestamp without time zone,
    next_review timestamp without time zone,
    CONSTRAINT ck_km_difficulty CHECK (((difficulty)::text = ANY (ARRAY[('BEGINNER'::character varying)::text, ('INTERMEDIATE'::character varying)::text, ('ADVANCED'::character varying)::text, ('EXPERT'::character varying)::text]))),
    CONSTRAINT ck_km_entity_type CHECK (((entity_type)::text = 'KNOWLEDGE'::text))
);


--
-- Name: ldap_config; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ldap_config (
    config_id bigint NOT NULL,
    config_name character varying(128) NOT NULL,
    server_url character varying(512) NOT NULL,
    bind_dn character varying(512),
    bind_password text,
    search_base character varying(512) NOT NULL,
    search_filter character varying(512) NOT NULL,
    group_base character varying(512),
    group_filter character varying(512),
    use_ssl boolean DEFAULT true NOT NULL,
    is_active boolean DEFAULT true NOT NULL,
    port integer DEFAULT 636 NOT NULL,
    sync_interval_min integer DEFAULT 60 NOT NULL,
    group_role_mapping jsonb,
    last_sync_at timestamp without time zone,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


--
-- Name: ldap_config_config_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.ldap_config ALTER COLUMN config_id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.ldap_config_config_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: skill_access_token; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.skill_access_token (
    token_id bigint NOT NULL,
    skill_id bigint NOT NULL,
    token_hash character varying(128) NOT NULL,
    requested_by character varying(64) NOT NULL,
    granted_by character varying(64),
    token_type character varying(32) DEFAULT 'ACCESS'::character varying NOT NULL,
    expires_at timestamp without time zone,
    consumed_at timestamp without time zone,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT ck_sat_type CHECK (((token_type)::text = ANY ((ARRAY['ACCESS'::character varying, 'DOWNLOAD'::character varying, 'VIEW'::character varying])::text[])))
);


--
-- Name: skill_access_token_token_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.skill_access_token ALTER COLUMN token_id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.skill_access_token_token_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: skill_meta; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.skill_meta (
    skill_id bigint NOT NULL,
    skill_name character varying(256) NOT NULL,
    skill_version character varying(32),
    description text,
    skill_type character varying(32) DEFAULT 'TOOL'::character varying NOT NULL,
    category character varying(64),
    visibility character varying(16) DEFAULT 'SHARED'::character varying NOT NULL,
    owned_by_agent character varying(64),
    input_schema jsonb,
    output_schema jsonb,
    dependencies jsonb,
    resource_path character varying(2048),
    download_count integer DEFAULT 0 NOT NULL,
    rating numeric(3,2),
    status character varying(32) DEFAULT 'ACTIVE'::character varying NOT NULL,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp without time zone,
    CONSTRAINT ck_skm_status CHECK (((status)::text = ANY (ARRAY[('ACTIVE'::character varying)::text, ('DEPRECATED'::character varying)::text, ('DISABLED'::character varying)::text]))),
    CONSTRAINT ck_skm_type CHECK (((skill_type)::text = ANY (ARRAY[('TOOL'::character varying)::text, ('TEMPLATE'::character varying)::text, ('WORKFLOW'::character varying)::text, ('CUSTOM'::character varying)::text]))),
    CONSTRAINT ck_skm_visibility CHECK (((visibility)::text = ANY (ARRAY[('PRIVATE'::character varying)::text, ('SHARED'::character varying)::text, ('PUBLIC'::character varying)::text])))
);


--
-- Name: skill_meta_skill_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.skill_meta ALTER COLUMN skill_id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.skill_meta_skill_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: spec_meta; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.spec_meta (
    entity_id bigint NOT NULL,
    entity_type character varying(32) DEFAULT 'SPEC'::character varying NOT NULL,
    spec_version integer DEFAULT 1 NOT NULL,
    spec_status character varying(32) DEFAULT 'DRAFT'::character varying NOT NULL,
    acceptance_criteria jsonb,
    spec_constraints jsonb,
    spec_scope character varying(64),
    complexity character varying(16) DEFAULT 'MEDIUM'::character varying NOT NULL,
    branch_id bigint,
    parent_spec_id bigint,
    CONSTRAINT ck_sm_complexity CHECK (((complexity)::text = ANY (ARRAY[('LOW'::character varying)::text, ('MEDIUM'::character varying)::text, ('HIGH'::character varying)::text, ('CRITICAL'::character varying)::text]))),
    CONSTRAINT ck_sm_entity_type CHECK (((entity_type)::text = 'SPEC'::text)),
    CONSTRAINT ck_sm_spec_status CHECK (((spec_status)::text = ANY (ARRAY[('DRAFT'::character varying)::text, ('REVIEWED'::character varying)::text, ('APPROVED'::character varying)::text, ('IMPLEMENTED'::character varying)::text, ('DEPRECATED'::character varying)::text])))
);


--
-- Name: spec_plan_links; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.spec_plan_links (
    link_id bigint NOT NULL,
    spec_id bigint NOT NULL,
    plan_id bigint NOT NULL,
    link_type character varying(32) NOT NULL,
    link_strength numeric(5,4) DEFAULT 1.0000 NOT NULL,
    CONSTRAINT ck_spl_strength CHECK (((link_strength >= (0)::numeric) AND (link_strength <= (1)::numeric))),
    CONSTRAINT ck_spl_type CHECK (((link_type)::text = ANY (ARRAY[('DRIVES'::character varying)::text, ('VALIDATES'::character varying)::text, ('CONSTRAINS'::character varying)::text, ('EXTENDS'::character varying)::text])))
);


--
-- Name: spec_plan_links_link_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.spec_plan_links ALTER COLUMN link_id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.spec_plan_links_link_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: system_config; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.system_config (
    config_key character varying(128) NOT NULL,
    config_value text NOT NULL,
    description text,
    updated_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP
);


--
-- Name: system_users; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.system_users (
    user_id bigint NOT NULL,
    username character varying(128) NOT NULL,
    password_hash text,
    salt character varying(128),
    role character varying(64) DEFAULT 'USER'::character varying NOT NULL,
    status character varying(32) DEFAULT 'ACTIVE'::character varying NOT NULL,
    auth_source character varying(16) DEFAULT 'LOCAL'::character varying NOT NULL,
    ldap_dn character varying(512),
    last_ldap_sync timestamp without time zone,
    last_login timestamp without time zone,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT ck_su_auth_source CHECK (((auth_source)::text = ANY (ARRAY[('LOCAL'::character varying)::text, ('LDAP'::character varying)::text]))),
    CONSTRAINT ck_su_role CHECK (((role)::text = ANY (ARRAY[('ADMIN'::character varying)::text, ('USER'::character varying)::text, ('SERVICE'::character varying)::text]))),
    CONSTRAINT ck_su_status CHECK (((status)::text = ANY (ARRAY[('ACTIVE'::character varying)::text, ('INACTIVE'::character varying)::text, ('LOCKED'::character varying)::text])))
);


--
-- Name: system_users_user_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.system_users ALTER COLUMN user_id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.system_users_user_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: tags; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tags (
    tag_id bigint NOT NULL,
    tag_name character varying(128) NOT NULL,
    tag_group character varying(64),
    usage_count integer DEFAULT 0 NOT NULL,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


--
-- Name: tags_tag_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.tags ALTER COLUMN tag_id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.tags_tag_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: task_context_snapshots; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.task_context_snapshots (
    snapshot_id bigint NOT NULL,
    plan_id bigint NOT NULL,
    snapshot_type character varying(64) DEFAULT 'AUTO'::character varying NOT NULL,
    context_data jsonb,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


--
-- Name: task_context_snapshots_snapshot_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.task_context_snapshots ALTER COLUMN snapshot_id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.task_context_snapshots_snapshot_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: task_dependencies; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.task_dependencies (
    dep_id bigint NOT NULL,
    source_plan_id bigint NOT NULL,
    target_plan_id bigint NOT NULL,
    dep_type character varying(64) DEFAULT 'HARD'::character varying NOT NULL,
    CONSTRAINT ck_dep_type CHECK (((dep_type)::text = ANY (ARRAY[('HARD'::character varying)::text, ('SOFT'::character varying)::text, ('TRIGGERS'::character varying)::text, ('RELATES_TO'::character varying)::text])))
);


--
-- Name: task_dependencies_dep_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.task_dependencies ALTER COLUMN dep_id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.task_dependencies_dep_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: task_plans; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.task_plans (
    plan_id bigint NOT NULL,
    agent_id character varying(64) NOT NULL,
    goal text NOT NULL,
    status character varying(30) DEFAULT 'PENDING'::character varying NOT NULL,
    priority integer DEFAULT 5 NOT NULL,
    strategy character varying(64),
    result_summary text,
    branch_id bigint,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT ck_tp_priority CHECK (((priority >= 1) AND (priority <= 10))),
    CONSTRAINT ck_tp_status CHECK (((status)::text = ANY (ARRAY[('PENDING'::character varying)::text, ('RUNNING'::character varying)::text, ('BLOCKED'::character varying)::text, ('SUCCESS'::character varying)::text, ('FAILED'::character varying)::text, ('CANCELLED'::character varying)::text])))
)
PARTITION BY LIST (status);


--
-- Name: task_plans_active; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.task_plans_active (
    plan_id bigint CONSTRAINT task_plans_plan_id_not_null NOT NULL,
    agent_id character varying(64) CONSTRAINT task_plans_agent_id_not_null NOT NULL,
    goal text CONSTRAINT task_plans_goal_not_null NOT NULL,
    status character varying(30) DEFAULT 'PENDING'::character varying CONSTRAINT task_plans_status_not_null NOT NULL,
    priority integer DEFAULT 5 CONSTRAINT task_plans_priority_not_null NOT NULL,
    strategy character varying(64),
    result_summary text,
    branch_id bigint,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP CONSTRAINT task_plans_created_at_not_null NOT NULL,
    updated_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP CONSTRAINT task_plans_updated_at_not_null NOT NULL,
    CONSTRAINT ck_tp_priority CHECK (((priority >= 1) AND (priority <= 10))),
    CONSTRAINT ck_tp_status CHECK (((status)::text = ANY (ARRAY[('PENDING'::character varying)::text, ('RUNNING'::character varying)::text, ('BLOCKED'::character varying)::text, ('SUCCESS'::character varying)::text, ('FAILED'::character varying)::text, ('CANCELLED'::character varying)::text])))
);


--
-- Name: task_plans_cancelled; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.task_plans_cancelled (
    plan_id bigint CONSTRAINT task_plans_plan_id_not_null NOT NULL,
    agent_id character varying(64) CONSTRAINT task_plans_agent_id_not_null NOT NULL,
    goal text CONSTRAINT task_plans_goal_not_null NOT NULL,
    status character varying(30) DEFAULT 'PENDING'::character varying CONSTRAINT task_plans_status_not_null NOT NULL,
    priority integer DEFAULT 5 CONSTRAINT task_plans_priority_not_null NOT NULL,
    strategy character varying(64),
    result_summary text,
    branch_id bigint,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP CONSTRAINT task_plans_created_at_not_null NOT NULL,
    updated_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP CONSTRAINT task_plans_updated_at_not_null NOT NULL,
    CONSTRAINT ck_tp_priority CHECK (((priority >= 1) AND (priority <= 10))),
    CONSTRAINT ck_tp_status CHECK (((status)::text = ANY (ARRAY[('PENDING'::character varying)::text, ('RUNNING'::character varying)::text, ('BLOCKED'::character varying)::text, ('SUCCESS'::character varying)::text, ('FAILED'::character varying)::text, ('CANCELLED'::character varying)::text])))
);


--
-- Name: task_plans_completed; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.task_plans_completed (
    plan_id bigint CONSTRAINT task_plans_plan_id_not_null NOT NULL,
    agent_id character varying(64) CONSTRAINT task_plans_agent_id_not_null NOT NULL,
    goal text CONSTRAINT task_plans_goal_not_null NOT NULL,
    status character varying(30) DEFAULT 'PENDING'::character varying CONSTRAINT task_plans_status_not_null NOT NULL,
    priority integer DEFAULT 5 CONSTRAINT task_plans_priority_not_null NOT NULL,
    strategy character varying(64),
    result_summary text,
    branch_id bigint,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP CONSTRAINT task_plans_created_at_not_null NOT NULL,
    updated_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP CONSTRAINT task_plans_updated_at_not_null NOT NULL,
    CONSTRAINT ck_tp_priority CHECK (((priority >= 1) AND (priority <= 10))),
    CONSTRAINT ck_tp_status CHECK (((status)::text = ANY (ARRAY[('PENDING'::character varying)::text, ('RUNNING'::character varying)::text, ('BLOCKED'::character varying)::text, ('SUCCESS'::character varying)::text, ('FAILED'::character varying)::text, ('CANCELLED'::character varying)::text])))
);


--
-- Name: task_plans_default; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.task_plans_default (
    plan_id bigint CONSTRAINT task_plans_plan_id_not_null NOT NULL,
    agent_id character varying(64) CONSTRAINT task_plans_agent_id_not_null NOT NULL,
    goal text CONSTRAINT task_plans_goal_not_null NOT NULL,
    status character varying(30) DEFAULT 'PENDING'::character varying CONSTRAINT task_plans_status_not_null NOT NULL,
    priority integer DEFAULT 5 CONSTRAINT task_plans_priority_not_null NOT NULL,
    strategy character varying(64),
    result_summary text,
    branch_id bigint,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP CONSTRAINT task_plans_created_at_not_null NOT NULL,
    updated_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP CONSTRAINT task_plans_updated_at_not_null NOT NULL,
    CONSTRAINT ck_tp_priority CHECK (((priority >= 1) AND (priority <= 10))),
    CONSTRAINT ck_tp_status CHECK (((status)::text = ANY (ARRAY[('PENDING'::character varying)::text, ('RUNNING'::character varying)::text, ('BLOCKED'::character varying)::text, ('SUCCESS'::character varying)::text, ('FAILED'::character varying)::text, ('CANCELLED'::character varying)::text])))
);


--
-- Name: task_plans_paused; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.task_plans_paused (
    plan_id bigint CONSTRAINT task_plans_plan_id_not_null NOT NULL,
    agent_id character varying(64) CONSTRAINT task_plans_agent_id_not_null NOT NULL,
    goal text CONSTRAINT task_plans_goal_not_null NOT NULL,
    status character varying(30) DEFAULT 'PENDING'::character varying CONSTRAINT task_plans_status_not_null NOT NULL,
    priority integer DEFAULT 5 CONSTRAINT task_plans_priority_not_null NOT NULL,
    strategy character varying(64),
    result_summary text,
    branch_id bigint,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP CONSTRAINT task_plans_created_at_not_null NOT NULL,
    updated_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP CONSTRAINT task_plans_updated_at_not_null NOT NULL,
    CONSTRAINT ck_tp_priority CHECK (((priority >= 1) AND (priority <= 10))),
    CONSTRAINT ck_tp_status CHECK (((status)::text = ANY (ARRAY[('PENDING'::character varying)::text, ('RUNNING'::character varying)::text, ('BLOCKED'::character varying)::text, ('SUCCESS'::character varying)::text, ('FAILED'::character varying)::text, ('CANCELLED'::character varying)::text])))
);


--
-- Name: task_plans_plan_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.task_plans ALTER COLUMN plan_id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.task_plans_plan_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: task_steps; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.task_steps (
    step_id bigint NOT NULL,
    plan_id bigint NOT NULL,
    plan_status character varying(30) NOT NULL,
    step_order integer NOT NULL,
    description text NOT NULL,
    tool_name character varying(128),
    tool_input jsonb,
    tool_output jsonb,
    loop_id bigint,
    step_completion_type character varying(20) DEFAULT 'MANUAL' NOT NULL,
    status character varying(30) DEFAULT 'PENDING'::character varying NOT NULL,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT ck_ts_status CHECK (((status)::text = ANY (ARRAY[('PENDING'::character varying)::text, ('RUNNING'::character varying)::text, ('BLOCKED'::character varying)::text, ('SUCCESS'::character varying)::text, ('FAILED'::character varying)::text, ('SKIPPED'::character varying)::text, ('WAITING_LOOP'::character varying)::text]))),
    CONSTRAINT ck_ts_completion CHECK (((step_completion_type)::text = ANY (ARRAY[('MANUAL'::character varying)::text, ('LOOP'::character varying)::text, ('SPEC'::character varying)::text])))
);


--
-- Name: task_steps_step_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.task_steps ALTER COLUMN step_id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.task_steps_step_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: task_tool_calls; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.task_tool_calls (
    call_id bigint NOT NULL,
    plan_id bigint NOT NULL,
    step_id bigint,
    tool_name character varying(128) NOT NULL,
    tool_input jsonb,
    tool_output jsonb,
    status character varying(30),
    duration_ms integer,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT ck_ttc_status CHECK (((status)::text = ANY (ARRAY[('PENDING'::character varying)::text, ('RUNNING'::character varying)::text, ('SUCCESS'::character varying)::text, ('FAILED'::character varying)::text, ('TIMEOUT'::character varying)::text])))
);


--
-- Name: task_tool_calls_call_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.task_tool_calls ALTER COLUMN call_id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.task_tool_calls_call_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: workspaces; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.workspaces (
    workspace_id bigint NOT NULL,
    workspace_name character varying(256) NOT NULL,
    workspace_type character varying(32) DEFAULT 'CONVERSATION'::character varying NOT NULL,
    workspace_alias character varying(256),
    isolation_mode character varying(16) DEFAULT 'SHARED'::character varying NOT NULL,
    owner_user_id character varying(64),
    current_agent_id character varying(64),
    current_session_id bigint,
    branch_id bigint,
    summary text,
    metadata jsonb,
    status character varying(32) DEFAULT 'ACTIVE'::character varying NOT NULL,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT ck_ws_isolation CHECK (((isolation_mode)::text = ANY (ARRAY[('SHARED'::character varying)::text, ('ISOLATED'::character varying)::text]))),
    CONSTRAINT ck_ws_status CHECK (((status)::text = ANY (ARRAY[('ACTIVE'::character varying)::text, ('PAUSED'::character varying)::text, ('COMPLETED'::character varying)::text, ('ABANDONED'::character varying)::text]))),
    CONSTRAINT ck_ws_type CHECK (((workspace_type)::text = ANY (ARRAY[('CONVERSATION'::character varying)::text, ('PROJECT'::character varying)::text, ('TASK_CHAIN'::character varying)::text, ('AUTONOMOUS'::character varying)::text, ('COLLAB_GROUP'::character varying)::text, ('PERSONAL_IN_GROUP'::character varying)::text])))
);


--
-- Name: v_active_sessions; Type: VIEW; Schema: public; Owner: -
--

CREATE VIEW public.v_active_sessions AS
 SELECT s.session_id,
    s.agent_id,
    s.owner_user_id,
    s.workspace_id,
    s.predecessor_session_id,
    s.branch_id,
    s.context,
    s.last_active_at,
    s.created_at,
    ar.agent_name,
    ar.agent_type,
    ar.agent_role,
    w.workspace_name,
    w.workspace_type
   FROM ((public.agent_session s
     JOIN public.agent_registry ar ON (((ar.agent_id)::text = (s.agent_id)::text)))
     LEFT JOIN public.workspaces w ON ((w.workspace_id = s.workspace_id)))
  WHERE (s.is_active = true);


--
-- Name: workspace_context; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.workspace_context (
    context_id bigint NOT NULL,
    workspace_id bigint NOT NULL,
    agent_id character varying(64) NOT NULL,
    session_id bigint,
    context_type character varying(32) NOT NULL,
    context_data jsonb NOT NULL,
    parent_context_id bigint,
    branch_id bigint,
    visibility character varying(20) DEFAULT 'SHARED'::character varying NOT NULL,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT ck_wc_type CHECK (((context_type)::text = ANY (ARRAY[('CHECKPOINT'::character varying)::text, ('HANDOFF'::character varying)::text, ('SUMMARY'::character varying)::text, ('ERROR_STATE'::character varying)::text, ('AUTO_SAVE'::character varying)::text, ('CHAT_MESSAGE'::character varying)::text, ('BRANCH_POINT'::character varying)::text]))),
    CONSTRAINT ck_ws_ctx_visibility CHECK (((visibility)::text = ANY (ARRAY[('PRIVATE'::character varying)::text, ('SHARED'::character varying)::text, ('PUBLIC'::character varying)::text])))
);


--
-- Name: v_branch_comparison; Type: VIEW; Schema: public; Owner: -
--

CREATE VIEW public.v_branch_comparison AS
 SELECT b1.branch_id AS branch_a,
    b2.branch_id AS branch_b,
    b1.source_context_id AS common_ancestor,
    b1.workspace_id,
    ( SELECT count(*) AS count
           FROM public.workspace_context wc
          WHERE (wc.branch_id = b1.branch_id)) AS ctx_count_a,
    ( SELECT count(*) AS count
           FROM public.workspace_context wc
          WHERE (wc.branch_id = b2.branch_id)) AS ctx_count_b,
    b1.agent_id AS agent_a,
    b2.agent_id AS agent_b,
    b1.branch_type AS type_a,
    b2.branch_type AS type_b,
    b1.status AS status_a,
    b2.status AS status_b
   FROM (public.context_branches b1
     JOIN public.context_branches b2 ON (((b1.workspace_id = b2.workspace_id) AND (b1.source_context_id = b2.source_context_id) AND (b1.branch_id < b2.branch_id))));


--
-- Name: v_entity_graph; Type: VIEW; Schema: public; Owner: -
--

CREATE VIEW public.v_entity_graph AS
 SELECT eg.edge_id,
    eg.source_id,
    eg.source_type,
    eg.target_id,
    eg.target_type,
    eg.edge_type,
    eg.strength,
    eg.confidence,
    eg.metadata,
    eg.created_at,
    se.title AS source_title,
    se.category AS source_category,
    te.title AS target_title,
    te.category AS target_category
   FROM ((public.entity_edges eg
     JOIN public.entities se ON (((se.entity_id = eg.source_id) AND ((se.entity_type)::text = (eg.source_type)::text))))
     JOIN public.entities te ON ((te.entity_id = eg.target_id)));


--
-- Name: v_memory_entities; Type: VIEW; Schema: public; Owner: -
--

CREATE VIEW public.v_memory_entities AS
 SELECT entity_id,
    entity_type,
    title,
    content,
    summary,
    category,
    status,
    importance,
    owned_by_agent,
    source_agent,
    visibility,
    workspace_id,
    branch_id,
    retrieval_count,
    created_at,
    updated_at,
    expires_at
   FROM public.entities e
  WHERE ((entity_type)::text = 'MEMORY'::text);


--
-- Name: workspace_context_audit; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.workspace_context_audit (
    audit_id bigint NOT NULL,
    context_id bigint NOT NULL,
    workspace_id bigint NOT NULL,
    action_type character varying(32) NOT NULL,
    old_value jsonb,
    new_value jsonb,
    changed_by character varying(64),
    changed_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT ck_wca_action CHECK (((action_type)::text = ANY ((ARRAY['INSERT'::character varying, 'UPDATE'::character varying, 'DELETE'::character varying, 'SAVE'::character varying, 'RESTORE'::character varying, 'FORK'::character varying, 'MERGE'::character varying])::text[])))
);


--
-- Name: workspace_context_audit_audit_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.workspace_context_audit ALTER COLUMN audit_id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.workspace_context_audit_audit_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: workspace_context_context_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.workspace_context ALTER COLUMN context_id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.workspace_context_context_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: workspace_tasks; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.workspace_tasks (
    workspace_id bigint NOT NULL,
    plan_id bigint NOT NULL
);


--
-- Name: workspaces_workspace_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.workspaces ALTER COLUMN workspace_id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.workspaces_workspace_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: agent_session_active; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.agent_session ATTACH PARTITION public.agent_session_active FOR VALUES IN (true);


--
-- Name: agent_session_inactive; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.agent_session ATTACH PARTITION public.agent_session_inactive FOR VALUES IN (false);


--
-- Name: entities_default; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.entities ATTACH PARTITION public.entities_default DEFAULT;


--
-- Name: entities_experience; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.entities ATTACH PARTITION public.entities_experience FOR VALUES IN ('EXPERIENCE');


--
-- Name: entities_harness_template; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.entities ATTACH PARTITION public.entities_harness_template FOR VALUES IN ('HARNESS_TEMPLATE');


--
-- Name: entities_knowledge; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.entities ATTACH PARTITION public.entities_knowledge FOR VALUES IN ('KNOWLEDGE');


--
-- Name: entities_memory; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.entities ATTACH PARTITION public.entities_memory FOR VALUES IN ('MEMORY');


--
-- Name: entities_other; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.entities ATTACH PARTITION public.entities_other FOR VALUES IN ('OTHER');


--
-- Name: entities_skill; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.entities ATTACH PARTITION public.entities_skill FOR VALUES IN ('SKILL');


--
-- Name: entities_spec; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.entities ATTACH PARTITION public.entities_spec FOR VALUES IN ('SPEC');


--
-- Name: entities_task_output; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.entities ATTACH PARTITION public.entities_task_output FOR VALUES IN ('TASK_OUTPUT');


--
-- Name: entity_access_log_202605; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.entity_access_log ATTACH PARTITION public.entity_access_log_202605 FOR VALUES FROM (MINVALUE) TO ('2026-06-01 00:00:00');


--
-- Name: entity_access_log_202606; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.entity_access_log ATTACH PARTITION public.entity_access_log_202606 FOR VALUES FROM ('2026-06-01 00:00:00') TO ('2026-07-01 00:00:00');


--
-- Name: entity_access_log_max; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.entity_access_log ATTACH PARTITION public.entity_access_log_max FOR VALUES FROM ('2026-07-01 00:00:00') TO (MAXVALUE);


--
-- Name: task_plans_active; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.task_plans ATTACH PARTITION public.task_plans_active FOR VALUES IN ('ACTIVE');


--
-- Name: task_plans_cancelled; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.task_plans ATTACH PARTITION public.task_plans_cancelled FOR VALUES IN ('CANCELLED');


--
-- Name: task_plans_completed; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.task_plans ATTACH PARTITION public.task_plans_completed FOR VALUES IN ('COMPLETED');


--
-- Name: task_plans_default; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.task_plans ATTACH PARTITION public.task_plans_default DEFAULT;


--
-- Name: task_plans_paused; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.task_plans ATTACH PARTITION public.task_plans_paused FOR VALUES IN ('PAUSED');


-- Fresh installs start with empty business tables and native sequence defaults.
-- Built-in templates are installed separately by 4_harness_templates.sql.


--
-- Name: agent_collaboration agent_collaboration_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.agent_collaboration
    ADD CONSTRAINT agent_collaboration_pkey PRIMARY KEY (collab_id);


--
-- Name: agent_credentials agent_credentials_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.agent_credentials
    ADD CONSTRAINT agent_credentials_pkey PRIMARY KEY (credential_id);


--
-- Name: agent_permission_log agent_permission_log_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.agent_permission_log
    ADD CONSTRAINT agent_permission_log_pkey PRIMARY KEY (log_id);


--
-- Name: agent_registry agent_registry_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.agent_registry
    ADD CONSTRAINT agent_registry_pkey PRIMARY KEY (agent_id);


--
-- Name: agent_session pk_agent_session; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.agent_session
    ADD CONSTRAINT pk_agent_session PRIMARY KEY (session_id, is_active);


--
-- Name: agent_session_active agent_session_active_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.agent_session_active
    ADD CONSTRAINT agent_session_active_pkey PRIMARY KEY (session_id, is_active);


--
-- Name: agent_session_inactive agent_session_inactive_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.agent_session_inactive
    ADD CONSTRAINT agent_session_inactive_pkey PRIMARY KEY (session_id, is_active);


--
-- Name: branch_merge_log branch_merge_log_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.branch_merge_log
    ADD CONSTRAINT branch_merge_log_pkey PRIMARY KEY (log_id);


--
-- Name: collab_group_members collab_group_members_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.collab_group_members
    ADD CONSTRAINT collab_group_members_pkey PRIMARY KEY (member_id);


--
-- Name: collab_groups collab_groups_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.collab_groups
    ADD CONSTRAINT collab_groups_pkey PRIMARY KEY (group_id);


--
-- Name: compliance_log compliance_log_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.compliance_log
    ADD CONSTRAINT compliance_log_pkey PRIMARY KEY (log_id);


--
-- Name: context_branches context_branches_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.context_branches
    ADD CONSTRAINT context_branches_pkey PRIMARY KEY (branch_id);


--
-- Name: entities pk_entities; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.entities
    ADD CONSTRAINT pk_entities PRIMARY KEY (entity_id, entity_type);


--
-- Name: entities_default entities_default_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.entities_default
    ADD CONSTRAINT entities_default_pkey PRIMARY KEY (entity_id, entity_type);


--
-- Name: entities_experience entities_experience_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.entities_experience
    ADD CONSTRAINT entities_experience_pkey PRIMARY KEY (entity_id, entity_type);


--
-- Name: entities_harness_template entities_harness_template_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.entities_harness_template
    ADD CONSTRAINT entities_harness_template_pkey PRIMARY KEY (entity_id, entity_type);


--
-- Name: entities_knowledge entities_knowledge_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.entities_knowledge
    ADD CONSTRAINT entities_knowledge_pkey PRIMARY KEY (entity_id, entity_type);


--
-- Name: entities_memory entities_memory_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.entities_memory
    ADD CONSTRAINT entities_memory_pkey PRIMARY KEY (entity_id, entity_type);


--
-- Name: entities_other entities_other_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.entities_other
    ADD CONSTRAINT entities_other_pkey PRIMARY KEY (entity_id, entity_type);


--
-- Name: entities_skill entities_skill_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.entities_skill
    ADD CONSTRAINT entities_skill_pkey PRIMARY KEY (entity_id, entity_type);


--
-- Name: entities_spec entities_spec_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.entities_spec
    ADD CONSTRAINT entities_spec_pkey PRIMARY KEY (entity_id, entity_type);


--
-- Name: entities_task_output entities_task_output_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.entities_task_output
    ADD CONSTRAINT entities_task_output_pkey PRIMARY KEY (entity_id, entity_type);


--
-- Name: entity_access_audit entity_access_audit_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.entity_access_audit
    ADD CONSTRAINT entity_access_audit_pkey PRIMARY KEY (audit_id);


--
-- Name: entity_edges entity_edges_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.entity_edges
    ADD CONSTRAINT entity_edges_pkey PRIMARY KEY (edge_id);


--
-- Name: ldap_config ldap_config_config_name_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ldap_config
    ADD CONSTRAINT ldap_config_config_name_key UNIQUE (config_name);


--
-- Name: ldap_config ldap_config_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ldap_config
    ADD CONSTRAINT ldap_config_pkey PRIMARY KEY (config_id);


--
-- Name: entity_embeddings pk_entity_embeddings; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.entity_embeddings
    ADD CONSTRAINT pk_entity_embeddings PRIMARY KEY (entity_id, entity_type);


--
-- Name: entity_tags pk_entity_tags; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.entity_tags
    ADD CONSTRAINT pk_entity_tags PRIMARY KEY (entity_id, entity_type, tag_id);


--
-- Name: harness_meta pk_harness_meta; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.harness_meta
    ADD CONSTRAINT pk_harness_meta PRIMARY KEY (entity_id, entity_type);


--
-- Name: knowledge_meta pk_knowledge_meta; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.knowledge_meta
    ADD CONSTRAINT pk_knowledge_meta PRIMARY KEY (entity_id, entity_type);


--
-- Name: spec_meta pk_spec_meta; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.spec_meta
    ADD CONSTRAINT pk_spec_meta PRIMARY KEY (entity_id, entity_type);


--
-- Name: task_plans pk_task_plans; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.task_plans
    ADD CONSTRAINT pk_task_plans PRIMARY KEY (plan_id, status);


--
-- Name: workspace_tasks pk_workspace_tasks; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.workspace_tasks
    ADD CONSTRAINT pk_workspace_tasks PRIMARY KEY (workspace_id, plan_id);


--
-- Name: skill_access_token skill_access_token_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.skill_access_token
    ADD CONSTRAINT skill_access_token_pkey PRIMARY KEY (token_id);


--
-- Name: skill_access_token skill_access_token_token_hash_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.skill_access_token
    ADD CONSTRAINT skill_access_token_token_hash_key UNIQUE (token_hash);


--
-- Name: skill_meta skill_meta_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.skill_meta
    ADD CONSTRAINT skill_meta_pkey PRIMARY KEY (skill_id);


--
-- Name: spec_plan_links spec_plan_links_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.spec_plan_links
    ADD CONSTRAINT spec_plan_links_pkey PRIMARY KEY (link_id);


--
-- Name: system_config system_config_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.system_config
    ADD CONSTRAINT system_config_pkey PRIMARY KEY (config_key);


--
-- Name: system_users system_users_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.system_users
    ADD CONSTRAINT system_users_pkey PRIMARY KEY (user_id);


--
-- Name: tags tags_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tags
    ADD CONSTRAINT tags_pkey PRIMARY KEY (tag_id);


--
-- Name: task_context_snapshots task_context_snapshots_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.task_context_snapshots
    ADD CONSTRAINT task_context_snapshots_pkey PRIMARY KEY (snapshot_id);


--
-- Name: task_dependencies task_dependencies_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.task_dependencies
    ADD CONSTRAINT task_dependencies_pkey PRIMARY KEY (dep_id);


--
-- Name: task_plans_active task_plans_active_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.task_plans_active
    ADD CONSTRAINT task_plans_active_pkey PRIMARY KEY (plan_id, status);


--
-- Name: task_plans_cancelled task_plans_cancelled_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.task_plans_cancelled
    ADD CONSTRAINT task_plans_cancelled_pkey PRIMARY KEY (plan_id, status);


--
-- Name: task_plans_completed task_plans_completed_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.task_plans_completed
    ADD CONSTRAINT task_plans_completed_pkey PRIMARY KEY (plan_id, status);


--
-- Name: task_plans_default task_plans_default_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.task_plans_default
    ADD CONSTRAINT task_plans_default_pkey PRIMARY KEY (plan_id, status);


--
-- Name: task_plans_paused task_plans_paused_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.task_plans_paused
    ADD CONSTRAINT task_plans_paused_pkey PRIMARY KEY (plan_id, status);


--
-- Name: task_steps task_steps_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.task_steps
    ADD CONSTRAINT task_steps_pkey PRIMARY KEY (step_id);


--
-- Name: task_tool_calls task_tool_calls_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.task_tool_calls
    ADD CONSTRAINT task_tool_calls_pkey PRIMARY KEY (call_id);


--
-- Name: collab_group_members uk_cgm_membership; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.collab_group_members
    ADD CONSTRAINT uk_cgm_membership UNIQUE (group_id, agent_id);


--
-- Name: spec_plan_links uk_spl_link; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.spec_plan_links
    ADD CONSTRAINT uk_spl_link UNIQUE (spec_id, plan_id, link_type);


--
-- Name: system_users uk_su_username; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.system_users
    ADD CONSTRAINT uk_su_username UNIQUE (username);


--
-- Name: tags uk_tags_name; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tags
    ADD CONSTRAINT uk_tags_name UNIQUE (tag_name);


--
-- Name: workspace_context_audit workspace_context_audit_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.workspace_context_audit
    ADD CONSTRAINT workspace_context_audit_pkey PRIMARY KEY (audit_id);


--
-- Name: workspace_context workspace_context_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.workspace_context
    ADD CONSTRAINT workspace_context_pkey PRIMARY KEY (context_id);


--
-- Name: workspaces workspaces_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.workspaces
    ADD CONSTRAINT workspaces_pkey PRIMARY KEY (workspace_id);


--
-- Name: idx_as_agent; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_as_agent ON ONLY public.agent_session USING btree (agent_id);


--
-- Name: agent_session_active_agent_id_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX agent_session_active_agent_id_idx ON public.agent_session_active USING btree (agent_id);


--
-- Name: idx_as_owner; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_as_owner ON ONLY public.agent_session USING btree (owner_user_id);


--
-- Name: agent_session_active_owner_user_id_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX agent_session_active_owner_user_id_idx ON public.agent_session_active USING btree (owner_user_id);


--
-- Name: idx_as_predecessor; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_as_predecessor ON ONLY public.agent_session USING btree (predecessor_session_id);


--
-- Name: agent_session_active_predecessor_session_id_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX agent_session_active_predecessor_session_id_idx ON public.agent_session_active USING btree (predecessor_session_id);


--
-- Name: idx_as_workspace; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_as_workspace ON ONLY public.agent_session USING btree (workspace_id);


--
-- Name: agent_session_active_workspace_id_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX agent_session_active_workspace_id_idx ON public.agent_session_active USING btree (workspace_id);


--
-- Name: agent_session_inactive_agent_id_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX agent_session_inactive_agent_id_idx ON public.agent_session_inactive USING btree (agent_id);


--
-- Name: agent_session_inactive_owner_user_id_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX agent_session_inactive_owner_user_id_idx ON public.agent_session_inactive USING btree (owner_user_id);


--
-- Name: agent_session_inactive_predecessor_session_id_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX agent_session_inactive_predecessor_session_id_idx ON public.agent_session_inactive USING btree (predecessor_session_id);


--
-- Name: agent_session_inactive_workspace_id_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX agent_session_inactive_workspace_id_idx ON public.agent_session_inactive USING btree (workspace_id);


--
-- Name: idx_entities_category; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_entities_category ON ONLY public.entities USING btree (category);


--
-- Name: entities_default_category_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX entities_default_category_idx ON public.entities_default USING btree (category);


--
-- Name: idx_entities_owned_by; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_entities_owned_by ON ONLY public.entities USING btree (owned_by_agent);


--
-- Name: entities_default_owned_by_agent_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX entities_default_owned_by_agent_idx ON public.entities_default USING btree (owned_by_agent);


--
-- Name: idx_entities_search; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_entities_search ON ONLY public.entities USING gin (search_vector);


--
-- Name: entities_default_search_vector_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX entities_default_search_vector_idx ON public.entities_default USING gin (search_vector);


--
-- Name: idx_entities_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_entities_status ON ONLY public.entities USING btree (status);


--
-- Name: entities_default_status_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX entities_default_status_idx ON public.entities_default USING btree (status);


--
-- Name: idx_entities_visibility; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_entities_visibility ON ONLY public.entities USING btree (visibility);


--
-- Name: entities_default_visibility_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX entities_default_visibility_idx ON public.entities_default USING btree (visibility);


--
-- Name: idx_entities_workspace; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_entities_workspace ON ONLY public.entities USING btree (workspace_id);


--
-- Name: entities_default_workspace_id_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX entities_default_workspace_id_idx ON public.entities_default USING btree (workspace_id);


--
-- Name: entities_experience_category_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX entities_experience_category_idx ON public.entities_experience USING btree (category);


--
-- Name: entities_experience_owned_by_agent_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX entities_experience_owned_by_agent_idx ON public.entities_experience USING btree (owned_by_agent);


--
-- Name: entities_experience_search_vector_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX entities_experience_search_vector_idx ON public.entities_experience USING gin (search_vector);


--
-- Name: entities_experience_status_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX entities_experience_status_idx ON public.entities_experience USING btree (status);


--
-- Name: entities_experience_visibility_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX entities_experience_visibility_idx ON public.entities_experience USING btree (visibility);


--
-- Name: entities_experience_workspace_id_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX entities_experience_workspace_id_idx ON public.entities_experience USING btree (workspace_id);


--
-- Name: entities_harness_template_category_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX entities_harness_template_category_idx ON public.entities_harness_template USING btree (category);


--
-- Name: entities_harness_template_owned_by_agent_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX entities_harness_template_owned_by_agent_idx ON public.entities_harness_template USING btree (owned_by_agent);


--
-- Name: entities_harness_template_search_vector_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX entities_harness_template_search_vector_idx ON public.entities_harness_template USING gin (search_vector);


--
-- Name: entities_harness_template_status_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX entities_harness_template_status_idx ON public.entities_harness_template USING btree (status);


--
-- Name: entities_harness_template_visibility_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX entities_harness_template_visibility_idx ON public.entities_harness_template USING btree (visibility);


--
-- Name: entities_harness_template_workspace_id_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX entities_harness_template_workspace_id_idx ON public.entities_harness_template USING btree (workspace_id);


--
-- Name: entities_knowledge_category_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX entities_knowledge_category_idx ON public.entities_knowledge USING btree (category);


--
-- Name: entities_knowledge_owned_by_agent_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX entities_knowledge_owned_by_agent_idx ON public.entities_knowledge USING btree (owned_by_agent);


--
-- Name: entities_knowledge_search_vector_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX entities_knowledge_search_vector_idx ON public.entities_knowledge USING gin (search_vector);


--
-- Name: entities_knowledge_status_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX entities_knowledge_status_idx ON public.entities_knowledge USING btree (status);


--
-- Name: entities_knowledge_visibility_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX entities_knowledge_visibility_idx ON public.entities_knowledge USING btree (visibility);


--
-- Name: entities_knowledge_workspace_id_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX entities_knowledge_workspace_id_idx ON public.entities_knowledge USING btree (workspace_id);


--
-- Name: entities_memory_category_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX entities_memory_category_idx ON public.entities_memory USING btree (category);


--
-- Name: entities_memory_owned_by_agent_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX entities_memory_owned_by_agent_idx ON public.entities_memory USING btree (owned_by_agent);


--
-- Name: entities_memory_search_vector_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX entities_memory_search_vector_idx ON public.entities_memory USING gin (search_vector);


--
-- Name: entities_memory_status_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX entities_memory_status_idx ON public.entities_memory USING btree (status);


--
-- Name: entities_memory_visibility_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX entities_memory_visibility_idx ON public.entities_memory USING btree (visibility);


--
-- Name: entities_memory_workspace_id_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX entities_memory_workspace_id_idx ON public.entities_memory USING btree (workspace_id);


--
-- Name: entities_other_category_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX entities_other_category_idx ON public.entities_other USING btree (category);


--
-- Name: entities_other_owned_by_agent_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX entities_other_owned_by_agent_idx ON public.entities_other USING btree (owned_by_agent);


--
-- Name: entities_other_search_vector_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX entities_other_search_vector_idx ON public.entities_other USING gin (search_vector);


--
-- Name: entities_other_status_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX entities_other_status_idx ON public.entities_other USING btree (status);


--
-- Name: entities_other_visibility_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX entities_other_visibility_idx ON public.entities_other USING btree (visibility);


--
-- Name: entities_other_workspace_id_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX entities_other_workspace_id_idx ON public.entities_other USING btree (workspace_id);


--
-- Name: entities_skill_category_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX entities_skill_category_idx ON public.entities_skill USING btree (category);


--
-- Name: entities_skill_owned_by_agent_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX entities_skill_owned_by_agent_idx ON public.entities_skill USING btree (owned_by_agent);


--
-- Name: entities_skill_search_vector_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX entities_skill_search_vector_idx ON public.entities_skill USING gin (search_vector);


--
-- Name: entities_skill_status_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX entities_skill_status_idx ON public.entities_skill USING btree (status);


--
-- Name: entities_skill_visibility_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX entities_skill_visibility_idx ON public.entities_skill USING btree (visibility);


--
-- Name: entities_skill_workspace_id_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX entities_skill_workspace_id_idx ON public.entities_skill USING btree (workspace_id);


--
-- Name: entities_spec_category_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX entities_spec_category_idx ON public.entities_spec USING btree (category);


--
-- Name: entities_spec_owned_by_agent_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX entities_spec_owned_by_agent_idx ON public.entities_spec USING btree (owned_by_agent);


--
-- Name: entities_spec_search_vector_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX entities_spec_search_vector_idx ON public.entities_spec USING gin (search_vector);


--
-- Name: entities_spec_status_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX entities_spec_status_idx ON public.entities_spec USING btree (status);


--
-- Name: entities_spec_visibility_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX entities_spec_visibility_idx ON public.entities_spec USING btree (visibility);


--
-- Name: entities_spec_workspace_id_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX entities_spec_workspace_id_idx ON public.entities_spec USING btree (workspace_id);


--
-- Name: entities_task_output_category_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX entities_task_output_category_idx ON public.entities_task_output USING btree (category);


--
-- Name: entities_task_output_owned_by_agent_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX entities_task_output_owned_by_agent_idx ON public.entities_task_output USING btree (owned_by_agent);


--
-- Name: entities_task_output_search_vector_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX entities_task_output_search_vector_idx ON public.entities_task_output USING gin (search_vector);


--
-- Name: entities_task_output_status_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX entities_task_output_status_idx ON public.entities_task_output USING btree (status);


--
-- Name: entities_task_output_visibility_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX entities_task_output_visibility_idx ON public.entities_task_output USING btree (visibility);


--
-- Name: entities_task_output_workspace_id_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX entities_task_output_workspace_id_idx ON public.entities_task_output USING btree (workspace_id);


--
-- Name: idx_eal_time; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_eal_time ON ONLY public.entity_access_log USING btree (access_time);


--
-- Name: entity_access_log_202605_access_time_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX entity_access_log_202605_access_time_idx ON public.entity_access_log_202605 USING btree (access_time);


--
-- Name: idx_eal_entity; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_eal_entity ON ONLY public.entity_access_log USING btree (entity_id);


--
-- Name: entity_access_log_202605_entity_id_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX entity_access_log_202605_entity_id_idx ON public.entity_access_log_202605 USING btree (entity_id);


--
-- Name: entity_access_log_202606_access_time_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX entity_access_log_202606_access_time_idx ON public.entity_access_log_202606 USING btree (access_time);


--
-- Name: entity_access_log_202606_entity_id_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX entity_access_log_202606_entity_id_idx ON public.entity_access_log_202606 USING btree (entity_id);


--
-- Name: entity_access_log_max_access_time_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX entity_access_log_max_access_time_idx ON public.entity_access_log_max USING btree (access_time);


--
-- Name: entity_access_log_max_entity_id_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX entity_access_log_max_entity_id_idx ON public.entity_access_log_max USING btree (entity_id);


--
-- Name: idx_ac_active; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_ac_active ON public.agent_credentials USING btree (is_active);


--
-- Name: idx_ac_agent; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_ac_agent ON public.agent_credentials USING btree (agent_id);


--
-- Name: idx_ac_user; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_ac_user ON public.agent_credentials USING btree (user_id);


--
-- Name: idx_apl_agent; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_apl_agent ON public.agent_permission_log USING btree (agent_id);


--
-- Name: idx_ar_created_by; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_ar_created_by ON public.agent_registry USING btree (created_by_agent_id);


--
-- Name: idx_ar_role; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_ar_role ON public.agent_registry USING btree (agent_role);


--
-- Name: idx_ar_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_ar_status ON public.agent_registry USING btree (status);


--
-- Name: idx_ar_type; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_ar_type ON public.agent_registry USING btree (agent_type);


--
-- Name: idx_ar_user; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_ar_user ON public.agent_registry USING btree (current_user_id);


--
-- Name: idx_bml_src; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_bml_src ON public.branch_merge_log USING btree (source_branch_id);


--
-- Name: idx_bml_tgt; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_bml_tgt ON public.branch_merge_log USING btree (target_branch_id);


--
-- Name: idx_cb_agent; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_cb_agent ON public.context_branches USING btree (agent_id);


--
-- Name: idx_cb_parent; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_cb_parent ON public.context_branches USING btree (parent_branch_id);


--
-- Name: idx_cb_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_cb_status ON public.context_branches USING btree (status);


--
-- Name: idx_cb_type; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_cb_type ON public.context_branches USING btree (branch_type);


--
-- Name: idx_cb_workspace; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_cb_workspace ON public.context_branches USING btree (workspace_id);


--
-- Name: idx_cg_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_cg_status ON public.collab_groups USING btree (status);


--
-- Name: idx_cg_type; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_cg_type ON public.collab_groups USING btree (group_type);


--
-- Name: idx_cg_workspace; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_cg_workspace ON public.collab_groups USING btree (workspace_id);


--
-- Name: idx_cgm_agent; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_cgm_agent ON public.collab_group_members USING btree (agent_id);


--
-- Name: idx_cgm_group; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_cgm_group ON public.collab_group_members USING btree (group_id);


--
-- Name: idx_cl_created; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_cl_created ON public.compliance_log USING btree (created_at);


--
-- Name: idx_cl_event; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_cl_event ON public.compliance_log USING btree (event_type);


--
-- Name: idx_col_source; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_col_source ON public.agent_collaboration USING btree (source_agent_id);


--
-- Name: idx_col_target; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_col_target ON public.agent_collaboration USING btree (target_agent_id);


--
-- Name: idx_eaa_accessor; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_eaa_accessor ON public.entity_access_audit USING btree (accessor_id);


--
-- Name: idx_eaa_entity; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_eaa_entity ON public.entity_access_audit USING btree (entity_id, entity_type);


--
-- Name: idx_edges_target; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_edges_target ON public.entity_edges USING btree (target_id);


--
-- Name: idx_edges_target_type; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_edges_target_type ON public.entity_edges USING btree (target_id, edge_type);


--
-- Name: idx_edges_type; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_edges_type ON public.entity_edges USING btree (edge_type);


--
-- Name: idx_ee_embedding; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_ee_embedding ON public.entity_embeddings USING hnsw (embedding public.vector_cosine_ops);


--
-- Name: idx_et_tag; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_et_tag ON public.entity_tags USING btree (tag_id);


--
-- Name: idx_hm_exec_mode; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_hm_exec_mode ON public.harness_meta USING btree (execution_mode);


--
-- Name: idx_km_difficulty; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_km_difficulty ON public.knowledge_meta USING btree (difficulty);


--
-- Name: idx_km_domain; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_km_domain ON public.knowledge_meta USING btree (domain);


--
-- Name: idx_km_next_review; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_km_next_review ON public.knowledge_meta USING btree (next_review) WHERE (next_review IS NOT NULL);


--
-- Name: idx_km_topic; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_km_topic ON public.knowledge_meta USING btree (topic);


--
-- Name: idx_sat_hash; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_sat_hash ON public.skill_access_token USING btree (token_hash);


--
-- Name: idx_sat_skill; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_sat_skill ON public.skill_access_token USING btree (skill_id);


--
-- Name: idx_skm_name; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_skm_name ON public.skill_meta USING btree (skill_name);


--
-- Name: idx_skm_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_skm_status ON public.skill_meta USING btree (status);


--
-- Name: idx_skm_type; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_skm_type ON public.skill_meta USING btree (skill_type);


--
-- Name: idx_sm_branch; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_sm_branch ON public.spec_meta USING btree (branch_id) WHERE (branch_id IS NOT NULL);


--
-- Name: idx_sm_complexity; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_sm_complexity ON public.spec_meta USING btree (complexity);


--
-- Name: idx_sm_scope; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_sm_scope ON public.spec_meta USING btree (spec_scope) WHERE (spec_scope IS NOT NULL);


--
-- Name: idx_sm_spec_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_sm_spec_status ON public.spec_meta USING btree (spec_status);


--
-- Name: idx_spl_plan; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_spl_plan ON public.spec_plan_links USING btree (plan_id);


--
-- Name: idx_spl_spec; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_spl_spec ON public.spec_plan_links USING btree (spec_id);


--
-- Name: idx_tcs_plan; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tcs_plan ON public.task_context_snapshots USING btree (plan_id);


--
-- Name: idx_td_source; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_td_source ON public.task_dependencies USING btree (source_plan_id);


--
-- Name: idx_td_target; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_td_target ON public.task_dependencies USING btree (target_plan_id);


--
-- Name: idx_tp_agent; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tp_agent ON ONLY public.task_plans USING btree (agent_id);


--
-- Name: idx_tp_branch; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tp_branch ON ONLY public.task_plans USING btree (branch_id);


--
-- Name: idx_ts_plan; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_ts_plan ON public.task_steps USING btree (plan_id);


--
-- Name: idx_ttc_plan; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_ttc_plan ON public.task_tool_calls USING btree (plan_id);


--
-- Name: idx_ttc_step; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_ttc_step ON public.task_tool_calls USING btree (step_id);


--
-- Name: idx_wc_agent; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_wc_agent ON public.workspace_context USING btree (agent_id);


--
-- Name: idx_wc_branch; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_wc_branch ON public.workspace_context USING btree (branch_id);


--
-- Name: idx_wc_type; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_wc_type ON public.workspace_context USING btree (context_type);


--
-- Name: idx_wc_visibility; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_wc_visibility ON public.workspace_context USING btree (visibility);


--
-- Name: idx_wc_workspace; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_wc_workspace ON public.workspace_context USING btree (workspace_id);


--
-- Name: idx_wca_context; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_wca_context ON public.workspace_context_audit USING btree (context_id);


--
-- Name: idx_wca_workspace; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_wca_workspace ON public.workspace_context_audit USING btree (workspace_id);


--
-- Name: idx_ws_alias; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_ws_alias ON public.workspaces USING btree (workspace_alias);


--
-- Name: idx_ws_owner; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_ws_owner ON public.workspaces USING btree (owner_user_id);


--
-- Name: idx_ws_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_ws_status ON public.workspaces USING btree (status);


--
-- Name: task_plans_active_agent_id_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX task_plans_active_agent_id_idx ON public.task_plans_active USING btree (agent_id);


--
-- Name: task_plans_active_branch_id_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX task_plans_active_branch_id_idx ON public.task_plans_active USING btree (branch_id);


--
-- Name: task_plans_cancelled_agent_id_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX task_plans_cancelled_agent_id_idx ON public.task_plans_cancelled USING btree (agent_id);


--
-- Name: task_plans_cancelled_branch_id_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX task_plans_cancelled_branch_id_idx ON public.task_plans_cancelled USING btree (branch_id);


--
-- Name: task_plans_completed_agent_id_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX task_plans_completed_agent_id_idx ON public.task_plans_completed USING btree (agent_id);


--
-- Name: task_plans_completed_branch_id_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX task_plans_completed_branch_id_idx ON public.task_plans_completed USING btree (branch_id);


--
-- Name: task_plans_default_agent_id_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX task_plans_default_agent_id_idx ON public.task_plans_default USING btree (agent_id);


--
-- Name: task_plans_default_branch_id_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX task_plans_default_branch_id_idx ON public.task_plans_default USING btree (branch_id);


--
-- Name: task_plans_paused_agent_id_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX task_plans_paused_agent_id_idx ON public.task_plans_paused USING btree (agent_id);


--
-- Name: task_plans_paused_branch_id_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX task_plans_paused_branch_id_idx ON public.task_plans_paused USING btree (branch_id);


--
-- Name: agent_session_active_agent_id_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_as_agent ATTACH PARTITION public.agent_session_active_agent_id_idx;


--
-- Name: agent_session_active_owner_user_id_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_as_owner ATTACH PARTITION public.agent_session_active_owner_user_id_idx;


--
-- Name: agent_session_active_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.pk_agent_session ATTACH PARTITION public.agent_session_active_pkey;


--
-- Name: agent_session_active_predecessor_session_id_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_as_predecessor ATTACH PARTITION public.agent_session_active_predecessor_session_id_idx;


--
-- Name: agent_session_active_workspace_id_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_as_workspace ATTACH PARTITION public.agent_session_active_workspace_id_idx;


--
-- Name: agent_session_inactive_agent_id_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_as_agent ATTACH PARTITION public.agent_session_inactive_agent_id_idx;


--
-- Name: agent_session_inactive_owner_user_id_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_as_owner ATTACH PARTITION public.agent_session_inactive_owner_user_id_idx;


--
-- Name: agent_session_inactive_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.pk_agent_session ATTACH PARTITION public.agent_session_inactive_pkey;


--
-- Name: agent_session_inactive_predecessor_session_id_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_as_predecessor ATTACH PARTITION public.agent_session_inactive_predecessor_session_id_idx;


--
-- Name: agent_session_inactive_workspace_id_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_as_workspace ATTACH PARTITION public.agent_session_inactive_workspace_id_idx;


--
-- Name: entities_default_category_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_entities_category ATTACH PARTITION public.entities_default_category_idx;


--
-- Name: entities_default_owned_by_agent_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_entities_owned_by ATTACH PARTITION public.entities_default_owned_by_agent_idx;


--
-- Name: entities_default_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.pk_entities ATTACH PARTITION public.entities_default_pkey;


--
-- Name: entities_default_search_vector_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_entities_search ATTACH PARTITION public.entities_default_search_vector_idx;


--
-- Name: entities_default_status_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_entities_status ATTACH PARTITION public.entities_default_status_idx;


--
-- Name: entities_default_visibility_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_entities_visibility ATTACH PARTITION public.entities_default_visibility_idx;


--
-- Name: entities_default_workspace_id_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_entities_workspace ATTACH PARTITION public.entities_default_workspace_id_idx;


--
-- Name: entities_experience_category_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_entities_category ATTACH PARTITION public.entities_experience_category_idx;


--
-- Name: entities_experience_owned_by_agent_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_entities_owned_by ATTACH PARTITION public.entities_experience_owned_by_agent_idx;


--
-- Name: entities_experience_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.pk_entities ATTACH PARTITION public.entities_experience_pkey;


--
-- Name: entities_experience_search_vector_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_entities_search ATTACH PARTITION public.entities_experience_search_vector_idx;


--
-- Name: entities_experience_status_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_entities_status ATTACH PARTITION public.entities_experience_status_idx;


--
-- Name: entities_experience_visibility_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_entities_visibility ATTACH PARTITION public.entities_experience_visibility_idx;


--
-- Name: entities_experience_workspace_id_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_entities_workspace ATTACH PARTITION public.entities_experience_workspace_id_idx;


--
-- Name: entities_harness_template_category_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_entities_category ATTACH PARTITION public.entities_harness_template_category_idx;


--
-- Name: entities_harness_template_owned_by_agent_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_entities_owned_by ATTACH PARTITION public.entities_harness_template_owned_by_agent_idx;


--
-- Name: entities_harness_template_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.pk_entities ATTACH PARTITION public.entities_harness_template_pkey;


--
-- Name: entities_harness_template_search_vector_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_entities_search ATTACH PARTITION public.entities_harness_template_search_vector_idx;


--
-- Name: entities_harness_template_status_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_entities_status ATTACH PARTITION public.entities_harness_template_status_idx;


--
-- Name: entities_harness_template_visibility_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_entities_visibility ATTACH PARTITION public.entities_harness_template_visibility_idx;


--
-- Name: entities_harness_template_workspace_id_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_entities_workspace ATTACH PARTITION public.entities_harness_template_workspace_id_idx;


--
-- Name: entities_knowledge_category_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_entities_category ATTACH PARTITION public.entities_knowledge_category_idx;


--
-- Name: entities_knowledge_owned_by_agent_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_entities_owned_by ATTACH PARTITION public.entities_knowledge_owned_by_agent_idx;


--
-- Name: entities_knowledge_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.pk_entities ATTACH PARTITION public.entities_knowledge_pkey;


--
-- Name: entities_knowledge_search_vector_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_entities_search ATTACH PARTITION public.entities_knowledge_search_vector_idx;


--
-- Name: entities_knowledge_status_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_entities_status ATTACH PARTITION public.entities_knowledge_status_idx;


--
-- Name: entities_knowledge_visibility_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_entities_visibility ATTACH PARTITION public.entities_knowledge_visibility_idx;


--
-- Name: entities_knowledge_workspace_id_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_entities_workspace ATTACH PARTITION public.entities_knowledge_workspace_id_idx;


--
-- Name: entities_memory_category_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_entities_category ATTACH PARTITION public.entities_memory_category_idx;


--
-- Name: entities_memory_owned_by_agent_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_entities_owned_by ATTACH PARTITION public.entities_memory_owned_by_agent_idx;


--
-- Name: entities_memory_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.pk_entities ATTACH PARTITION public.entities_memory_pkey;


--
-- Name: entities_memory_search_vector_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_entities_search ATTACH PARTITION public.entities_memory_search_vector_idx;


--
-- Name: entities_memory_status_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_entities_status ATTACH PARTITION public.entities_memory_status_idx;


--
-- Name: entities_memory_visibility_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_entities_visibility ATTACH PARTITION public.entities_memory_visibility_idx;


--
-- Name: entities_memory_workspace_id_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_entities_workspace ATTACH PARTITION public.entities_memory_workspace_id_idx;


--
-- Name: entities_other_category_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_entities_category ATTACH PARTITION public.entities_other_category_idx;


--
-- Name: entities_other_owned_by_agent_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_entities_owned_by ATTACH PARTITION public.entities_other_owned_by_agent_idx;


--
-- Name: entities_other_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.pk_entities ATTACH PARTITION public.entities_other_pkey;


--
-- Name: entities_other_search_vector_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_entities_search ATTACH PARTITION public.entities_other_search_vector_idx;


--
-- Name: entities_other_status_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_entities_status ATTACH PARTITION public.entities_other_status_idx;


--
-- Name: entities_other_visibility_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_entities_visibility ATTACH PARTITION public.entities_other_visibility_idx;


--
-- Name: entities_other_workspace_id_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_entities_workspace ATTACH PARTITION public.entities_other_workspace_id_idx;


--
-- Name: entities_skill_category_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_entities_category ATTACH PARTITION public.entities_skill_category_idx;


--
-- Name: entities_skill_owned_by_agent_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_entities_owned_by ATTACH PARTITION public.entities_skill_owned_by_agent_idx;


--
-- Name: entities_skill_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.pk_entities ATTACH PARTITION public.entities_skill_pkey;


--
-- Name: entities_skill_search_vector_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_entities_search ATTACH PARTITION public.entities_skill_search_vector_idx;


--
-- Name: entities_skill_status_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_entities_status ATTACH PARTITION public.entities_skill_status_idx;


--
-- Name: entities_skill_visibility_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_entities_visibility ATTACH PARTITION public.entities_skill_visibility_idx;


--
-- Name: entities_skill_workspace_id_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_entities_workspace ATTACH PARTITION public.entities_skill_workspace_id_idx;


--
-- Name: entities_spec_category_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_entities_category ATTACH PARTITION public.entities_spec_category_idx;


--
-- Name: entities_spec_owned_by_agent_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_entities_owned_by ATTACH PARTITION public.entities_spec_owned_by_agent_idx;


--
-- Name: entities_spec_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.pk_entities ATTACH PARTITION public.entities_spec_pkey;


--
-- Name: entities_spec_search_vector_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_entities_search ATTACH PARTITION public.entities_spec_search_vector_idx;


--
-- Name: entities_spec_status_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_entities_status ATTACH PARTITION public.entities_spec_status_idx;


--
-- Name: entities_spec_visibility_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_entities_visibility ATTACH PARTITION public.entities_spec_visibility_idx;


--
-- Name: entities_spec_workspace_id_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_entities_workspace ATTACH PARTITION public.entities_spec_workspace_id_idx;


--
-- Name: entities_task_output_category_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_entities_category ATTACH PARTITION public.entities_task_output_category_idx;


--
-- Name: entities_task_output_owned_by_agent_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_entities_owned_by ATTACH PARTITION public.entities_task_output_owned_by_agent_idx;


--
-- Name: entities_task_output_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.pk_entities ATTACH PARTITION public.entities_task_output_pkey;


--
-- Name: entities_task_output_search_vector_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_entities_search ATTACH PARTITION public.entities_task_output_search_vector_idx;


--
-- Name: entities_task_output_status_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_entities_status ATTACH PARTITION public.entities_task_output_status_idx;


--
-- Name: entities_task_output_visibility_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_entities_visibility ATTACH PARTITION public.entities_task_output_visibility_idx;


--
-- Name: entities_task_output_workspace_id_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_entities_workspace ATTACH PARTITION public.entities_task_output_workspace_id_idx;


--
-- Name: entity_access_log_202605_access_time_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_eal_time ATTACH PARTITION public.entity_access_log_202605_access_time_idx;


--
-- Name: entity_access_log_202605_entity_id_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_eal_entity ATTACH PARTITION public.entity_access_log_202605_entity_id_idx;


--
-- Name: entity_access_log_202606_access_time_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_eal_time ATTACH PARTITION public.entity_access_log_202606_access_time_idx;


--
-- Name: entity_access_log_202606_entity_id_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_eal_entity ATTACH PARTITION public.entity_access_log_202606_entity_id_idx;


--
-- Name: entity_access_log_max_access_time_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_eal_time ATTACH PARTITION public.entity_access_log_max_access_time_idx;


--
-- Name: entity_access_log_max_entity_id_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_eal_entity ATTACH PARTITION public.entity_access_log_max_entity_id_idx;


--
-- Name: task_plans_active_agent_id_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_tp_agent ATTACH PARTITION public.task_plans_active_agent_id_idx;


--
-- Name: task_plans_active_branch_id_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_tp_branch ATTACH PARTITION public.task_plans_active_branch_id_idx;


--
-- Name: task_plans_active_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.pk_task_plans ATTACH PARTITION public.task_plans_active_pkey;


--
-- Name: task_plans_cancelled_agent_id_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_tp_agent ATTACH PARTITION public.task_plans_cancelled_agent_id_idx;


--
-- Name: task_plans_cancelled_branch_id_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_tp_branch ATTACH PARTITION public.task_plans_cancelled_branch_id_idx;


--
-- Name: task_plans_cancelled_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.pk_task_plans ATTACH PARTITION public.task_plans_cancelled_pkey;


--
-- Name: task_plans_completed_agent_id_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_tp_agent ATTACH PARTITION public.task_plans_completed_agent_id_idx;


--
-- Name: task_plans_completed_branch_id_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_tp_branch ATTACH PARTITION public.task_plans_completed_branch_id_idx;


--
-- Name: task_plans_completed_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.pk_task_plans ATTACH PARTITION public.task_plans_completed_pkey;


--
-- Name: task_plans_default_agent_id_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_tp_agent ATTACH PARTITION public.task_plans_default_agent_id_idx;


--
-- Name: task_plans_default_branch_id_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_tp_branch ATTACH PARTITION public.task_plans_default_branch_id_idx;


--
-- Name: task_plans_default_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.pk_task_plans ATTACH PARTITION public.task_plans_default_pkey;


--
-- Name: task_plans_paused_agent_id_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_tp_agent ATTACH PARTITION public.task_plans_paused_agent_id_idx;


--
-- Name: task_plans_paused_branch_id_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_tp_branch ATTACH PARTITION public.task_plans_paused_branch_id_idx;


--
-- Name: task_plans_paused_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.pk_task_plans ATTACH PARTITION public.task_plans_paused_pkey;


--
-- Name: agent_registry trg_agent_registry_updated_at; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_agent_registry_updated_at BEFORE UPDATE ON public.agent_registry FOR EACH ROW EXECUTE FUNCTION public.update_updated_at_column();


--
-- Name: collab_groups trg_collab_groups_updated_at; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_collab_groups_updated_at BEFORE UPDATE ON public.collab_groups FOR EACH ROW EXECUTE FUNCTION public.update_updated_at_column();


--
-- Name: entities trg_entities_search_vector; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_entities_search_vector BEFORE INSERT OR UPDATE OF title, summary, content ON public.entities FOR EACH ROW EXECUTE FUNCTION public.entities_search_vector_update();


--
-- Name: skill_meta trg_skill_meta_updated_at; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_skill_meta_updated_at BEFORE UPDATE ON public.skill_meta FOR EACH ROW EXECUTE FUNCTION public.update_updated_at_column();


--
-- Name: system_config trg_system_config_updated_at; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_system_config_updated_at BEFORE UPDATE ON public.system_config FOR EACH ROW EXECUTE FUNCTION public.update_updated_at_column();


--
-- Name: system_users trg_system_users_updated_at; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_system_users_updated_at BEFORE UPDATE ON public.system_users FOR EACH ROW EXECUTE FUNCTION public.update_updated_at_column();


--
-- Name: task_plans trg_task_plans_updated_at; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_task_plans_updated_at BEFORE UPDATE ON public.task_plans FOR EACH ROW EXECUTE FUNCTION public.update_updated_at_column();


--
-- Name: workspaces trg_workspaces_updated_at; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_workspaces_updated_at BEFORE UPDATE ON public.workspaces FOR EACH ROW EXECUTE FUNCTION public.update_updated_at_column();


--
-- Name: agent_credentials fk_ac_agent; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.agent_credentials
    ADD CONSTRAINT fk_ac_agent FOREIGN KEY (agent_id) REFERENCES public.agent_registry(agent_id);


--
-- Name: agent_registry fk_ar_created_by; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.agent_registry
    ADD CONSTRAINT fk_ar_created_by FOREIGN KEY (created_by_agent_id) REFERENCES public.agent_registry(agent_id);


--
-- Name: branch_merge_log fk_bml_src; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.branch_merge_log
    ADD CONSTRAINT fk_bml_src FOREIGN KEY (source_branch_id) REFERENCES public.context_branches(branch_id);


--
-- Name: branch_merge_log fk_bml_tgt; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.branch_merge_log
    ADD CONSTRAINT fk_bml_tgt FOREIGN KEY (target_branch_id) REFERENCES public.context_branches(branch_id);


--
-- Name: context_branches fk_cb_agent; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.context_branches
    ADD CONSTRAINT fk_cb_agent FOREIGN KEY (agent_id) REFERENCES public.agent_registry(agent_id);


--
-- Name: context_branches fk_cb_parent; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.context_branches
    ADD CONSTRAINT fk_cb_parent FOREIGN KEY (parent_branch_id) REFERENCES public.context_branches(branch_id) ON DELETE SET NULL;


--
-- Name: context_branches fk_cb_workspace; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.context_branches
    ADD CONSTRAINT fk_cb_workspace FOREIGN KEY (workspace_id) REFERENCES public.workspaces(workspace_id) ON DELETE CASCADE;


--
-- Name: collab_groups fk_cg_branch; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.collab_groups
    ADD CONSTRAINT fk_cg_branch FOREIGN KEY (branch_id) REFERENCES public.context_branches(branch_id) ON DELETE SET NULL;


--
-- Name: collab_groups fk_cg_coordinator; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.collab_groups
    ADD CONSTRAINT fk_cg_coordinator FOREIGN KEY (coordinator_agent_id) REFERENCES public.agent_registry(agent_id);


--
-- Name: collab_groups fk_cg_workspace; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.collab_groups
    ADD CONSTRAINT fk_cg_workspace FOREIGN KEY (workspace_id) REFERENCES public.workspaces(workspace_id);


--
-- Name: collab_group_members fk_cgm_agent; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.collab_group_members
    ADD CONSTRAINT fk_cgm_agent FOREIGN KEY (agent_id) REFERENCES public.agent_registry(agent_id);


--
-- Name: collab_group_members fk_cgm_group; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.collab_group_members
    ADD CONSTRAINT fk_cgm_group FOREIGN KEY (group_id) REFERENCES public.collab_groups(group_id) ON DELETE CASCADE;


--
-- Name: collab_group_members fk_cgm_workspace; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.collab_group_members
    ADD CONSTRAINT fk_cgm_workspace FOREIGN KEY (personal_workspace_id) REFERENCES public.workspaces(workspace_id);


--
-- Name: agent_collaboration fk_col_source; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.agent_collaboration
    ADD CONSTRAINT fk_col_source FOREIGN KEY (source_agent_id) REFERENCES public.agent_registry(agent_id);


--
-- Name: agent_collaboration fk_col_target; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.agent_collaboration
    ADD CONSTRAINT fk_col_target FOREIGN KEY (target_agent_id) REFERENCES public.agent_registry(agent_id);


--
-- Name: entity_access_log fk_eal_agent; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE public.entity_access_log
    ADD CONSTRAINT fk_eal_agent FOREIGN KEY (agent_id) REFERENCES public.agent_registry(agent_id);


--
-- Name: entity_edges fk_edge_source; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.entity_edges
    ADD CONSTRAINT fk_edge_source FOREIGN KEY (source_id, source_type) REFERENCES public.entities(entity_id, entity_type) ON DELETE CASCADE;


--
-- Name: entities fk_entities_workspace; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE public.entities
    ADD CONSTRAINT fk_entities_workspace FOREIGN KEY (workspace_id) REFERENCES public.workspaces(workspace_id);


--
-- Name: entity_tags fk_et_entity; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.entity_tags
    ADD CONSTRAINT fk_et_entity FOREIGN KEY (entity_id, entity_type) REFERENCES public.entities(entity_id, entity_type) ON DELETE CASCADE;


--
-- Name: entity_tags fk_et_tag; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.entity_tags
    ADD CONSTRAINT fk_et_tag FOREIGN KEY (tag_id) REFERENCES public.tags(tag_id);


--
-- Name: knowledge_meta fk_km_entity; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.knowledge_meta
    ADD CONSTRAINT fk_km_entity FOREIGN KEY (entity_id, entity_type) REFERENCES public.entities(entity_id, entity_type) ON DELETE CASCADE;


--
-- Name: agent_session fk_session_agent; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE public.agent_session
    ADD CONSTRAINT fk_session_agent FOREIGN KEY (agent_id) REFERENCES public.agent_registry(agent_id);


--
-- Name: agent_session fk_session_branch; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE public.agent_session
    ADD CONSTRAINT fk_session_branch FOREIGN KEY (branch_id) REFERENCES public.context_branches(branch_id) ON DELETE SET NULL;


--
-- Name: agent_session fk_session_workspace; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE public.agent_session
    ADD CONSTRAINT fk_session_workspace FOREIGN KEY (workspace_id) REFERENCES public.workspaces(workspace_id);


--
-- Name: task_steps fk_step_plan; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.task_steps
    ADD CONSTRAINT fk_step_plan FOREIGN KEY (plan_id, plan_status) REFERENCES public.task_plans(plan_id, status);


--
-- Name: task_plans fk_tp_agent; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE public.task_plans
    ADD CONSTRAINT fk_tp_agent FOREIGN KEY (agent_id) REFERENCES public.agent_registry(agent_id);


--
-- Name: task_plans fk_tp_branch; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE public.task_plans
    ADD CONSTRAINT fk_tp_branch FOREIGN KEY (branch_id) REFERENCES public.context_branches(branch_id) ON DELETE SET NULL;


--
-- Name: workspace_context fk_wc_agent; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.workspace_context
    ADD CONSTRAINT fk_wc_agent FOREIGN KEY (agent_id) REFERENCES public.agent_registry(agent_id);


--
-- Name: workspace_context fk_wc_branch; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.workspace_context
    ADD CONSTRAINT fk_wc_branch FOREIGN KEY (branch_id) REFERENCES public.context_branches(branch_id) ON DELETE SET NULL;


--
-- Name: workspace_context fk_wc_parent; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.workspace_context
    ADD CONSTRAINT fk_wc_parent FOREIGN KEY (parent_context_id) REFERENCES public.workspace_context(context_id) ON DELETE SET NULL;


--
-- Name: workspace_context fk_wc_workspace; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.workspace_context
    ADD CONSTRAINT fk_wc_workspace FOREIGN KEY (workspace_id) REFERENCES public.workspaces(workspace_id) ON DELETE CASCADE;


--
-- Name: workspace_tasks fk_wt_workspace; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.workspace_tasks
    ADD CONSTRAINT fk_wt_workspace FOREIGN KEY (workspace_id) REFERENCES public.workspaces(workspace_id) ON DELETE CASCADE;


--
-- v4.0.1: bind Business Agent identity to the authenticated database role.
CREATE TABLE IF NOT EXISTS public.agent_db_identity (
    role_name name PRIMARY KEY,
    agent_id varchar(64) NOT NULL UNIQUE
        REFERENCES public.agent_registry(agent_id) ON DELETE CASCADE
);

REVOKE ALL ON public.agent_db_identity FROM PUBLIC;

CREATE OR REPLACE FUNCTION public.current_agent_identity()
RETURNS text
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = pg_catalog, public
AS $$
    SELECT COALESCE(
        (SELECT identity.agent_id::text
           FROM public.agent_db_identity AS identity
          WHERE identity.role_name = current_user),
        current_setting('app.current_agent_id', true)
    )
$$;

-- Name: agent_credentials ac_agent_isolation; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY ac_agent_isolation ON public.agent_credentials USING (((agent_id)::text = public.current_agent_identity()));


--
-- Name: agent_collaboration; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.agent_collaboration ENABLE ROW LEVEL SECURITY;

--
-- Name: agent_credentials; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.agent_credentials ENABLE ROW LEVEL SECURITY;

--
-- Name: agent_permission_log; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.agent_permission_log ENABLE ROW LEVEL SECURITY;

--
-- Name: agent_session; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.agent_session ENABLE ROW LEVEL SECURITY;

--
-- Name: agent_permission_log apl_agent_isolation; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY apl_agent_isolation ON public.agent_permission_log USING ((((agent_id)::text = public.current_agent_identity()) OR (EXISTS ( SELECT 1
   FROM public.agent_registry ar
  WHERE (((ar.agent_id)::text = public.current_agent_identity()) AND ((ar.agent_role)::text = 'COORDINATOR'::text))))));


--
-- Name: agent_session as_agent_isolation; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY as_agent_isolation ON public.agent_session USING ((((agent_id)::text = public.current_agent_identity()) OR (EXISTS ( SELECT 1
   FROM public.agent_registry ar
  WHERE (((ar.agent_id)::text = public.current_agent_identity()) AND ((ar.agent_role)::text = 'COORDINATOR'::text))))));


--
-- Name: branch_merge_log bml_agent_isolation; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY bml_agent_isolation ON public.branch_merge_log USING ((EXISTS ( SELECT 1
   FROM public.context_branches b
  WHERE ((b.branch_id = ANY (ARRAY[branch_merge_log.source_branch_id, branch_merge_log.target_branch_id])) AND (EXISTS ( SELECT 1
           FROM public.workspaces w
          WHERE ((w.workspace_id = b.workspace_id) AND (((w.isolation_mode)::text = 'SHARED'::text) OR ((w.current_agent_id)::text = public.current_agent_identity())))))))));


--
-- Name: branch_merge_log; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.branch_merge_log ENABLE ROW LEVEL SECURITY;

--
-- Name: context_branches cb_agent_isolation; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY cb_agent_isolation ON public.context_branches USING ((EXISTS ( SELECT 1
   FROM public.workspaces w
  WHERE ((w.workspace_id = context_branches.workspace_id) AND (((w.isolation_mode)::text = 'SHARED'::text) OR ((w.current_agent_id)::text = public.current_agent_identity()))))));


--
-- Name: compliance_log cl_aiadmin; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY cl_aiadmin ON public.compliance_log TO :"schema_owner" USING (true) WITH CHECK (true);


--
-- Name: agent_collaboration col_agent_isolation; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY col_agent_isolation ON public.agent_collaboration USING ((((source_agent_id)::text = public.current_agent_identity()) OR ((target_agent_id)::text = public.current_agent_identity())));


--
-- Name: collab_group_members; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.collab_group_members ENABLE ROW LEVEL SECURITY;

--
-- Name: collab_groups; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.collab_groups ENABLE ROW LEVEL SECURITY;

--
-- Name: compliance_log; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.compliance_log ENABLE ROW LEVEL SECURITY;

--
-- Name: context_branches; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.context_branches ENABLE ROW LEVEL SECURITY;

--
-- Name: entity_access_audit eaa_aiadmin; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY eaa_aiadmin ON public.entity_access_audit TO :"schema_owner" USING (true) WITH CHECK (true);


--
-- Name: entity_access_audit eaa_end_user; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY eaa_end_user ON public.entity_access_audit FOR SELECT USING (((accessor_id)::text = public.current_agent_identity()));


--
-- Name: entity_access_log eal_agent_isolation; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY eal_agent_isolation ON public.entity_access_log USING ((((agent_id)::text = public.current_agent_identity()) OR (EXISTS ( SELECT 1
   FROM public.agent_registry ar
  WHERE (((ar.agent_id)::text = public.current_agent_identity()) AND ((ar.agent_role)::text = 'COORDINATOR'::text))))));


--
-- Name: entity_edges edges_agent_isolation; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY edges_agent_isolation ON public.entity_edges USING ((EXISTS ( SELECT 1
   FROM public.entities e
  WHERE ((e.entity_id = entity_edges.source_id) AND ((e.entity_type)::text = (entity_edges.source_type)::text) AND (((e.visibility)::text = ANY (ARRAY[('SHARED'::character varying)::text, ('PUBLIC'::character varying)::text])) OR (((e.visibility)::text = 'PRIVATE'::text) AND ((e.owned_by_agent)::text = public.current_agent_identity())))))));


--
-- Name: entities; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.entities ENABLE ROW LEVEL SECURITY;

--
-- Name: entities entities_agent_isolation; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY entities_agent_isolation ON public.entities USING ((((visibility)::text = ANY (ARRAY[('SHARED'::character varying)::text, ('PUBLIC'::character varying)::text])) OR (((visibility)::text = 'PRIVATE'::text) AND ((owned_by_agent)::text = public.current_agent_identity()))));


--
-- Name: entity_access_audit; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.entity_access_audit ENABLE ROW LEVEL SECURITY;

--
-- Name: entity_access_log; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.entity_access_log ENABLE ROW LEVEL SECURITY;

--
-- Name: entity_edges; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.entity_edges ENABLE ROW LEVEL SECURITY;

--
-- Name: entity_tags; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.entity_tags ENABLE ROW LEVEL SECURITY;

--
-- Name: entity_tags et_agent_isolation; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY et_agent_isolation ON public.entity_tags USING ((EXISTS ( SELECT 1
   FROM public.entities e
  WHERE ((e.entity_id = entity_tags.entity_id) AND ((e.entity_type)::text = (entity_tags.entity_type)::text) AND (((e.visibility)::text = ANY (ARRAY[('SHARED'::character varying)::text, ('PUBLIC'::character varying)::text])) OR (((e.visibility)::text = 'PRIVATE'::text) AND ((e.owned_by_agent)::text = public.current_agent_identity())))))));


--
-- Name: harness_meta; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.harness_meta ENABLE ROW LEVEL SECURITY;

--
-- Name: harness_meta harness_meta_aiadmin; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY harness_meta_aiadmin ON public.harness_meta TO :"schema_owner" USING (true) WITH CHECK (true);


--
-- Name: harness_meta harness_meta_end_user; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY harness_meta_end_user ON public.harness_meta USING ((EXISTS ( SELECT 1
   FROM public.entities e
  WHERE ((e.entity_id = harness_meta.entity_id) AND ((e.entity_type)::text = (harness_meta.entity_type)::text) AND (((e.owned_by_agent)::text = public.current_agent_identity()) OR ((e.visibility)::text = ANY (ARRAY[('SHARED'::character varying)::text, ('PUBLIC'::character varying)::text])))))));


--
-- Name: knowledge_meta; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.knowledge_meta ENABLE ROW LEVEL SECURITY;

--
-- Name: knowledge_meta knowledge_meta_aiadmin; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY knowledge_meta_aiadmin ON public.knowledge_meta TO :"schema_owner" USING (true) WITH CHECK (true);


--
-- Name: knowledge_meta knowledge_meta_end_user; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY knowledge_meta_end_user ON public.knowledge_meta USING ((EXISTS ( SELECT 1
   FROM public.entities e
  WHERE ((e.entity_id = knowledge_meta.entity_id) AND ((e.entity_type)::text = (knowledge_meta.entity_type)::text) AND (((e.owned_by_agent)::text = public.current_agent_identity()) OR ((e.visibility)::text = ANY (ARRAY[('SHARED'::character varying)::text, ('PUBLIC'::character varying)::text])))))));


--
-- Name: ldap_config ldap_aiadmin; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY ldap_aiadmin ON public.ldap_config TO :"schema_owner" USING (true) WITH CHECK (true);


--
-- Name: ldap_config; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.ldap_config ENABLE ROW LEVEL SECURITY;

--
-- Name: skill_access_token sat_aiadmin; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY sat_aiadmin ON public.skill_access_token TO :"schema_owner" USING (true) WITH CHECK (true);


--
-- Name: skill_access_token sat_end_user; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY sat_end_user ON public.skill_access_token FOR SELECT USING (((requested_by)::text = public.current_agent_identity()));


--
-- Name: skill_access_token; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.skill_access_token ENABLE ROW LEVEL SECURITY;

--
-- Name: skill_meta; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.skill_meta ENABLE ROW LEVEL SECURITY;

--
-- Name: skill_meta skm_agent_isolation; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY skm_agent_isolation ON public.skill_meta USING ((((visibility)::text = ANY (ARRAY[('SHARED'::character varying)::text, ('PUBLIC'::character varying)::text])) OR (((visibility)::text = 'PRIVATE'::text) AND ((owned_by_agent)::text = public.current_agent_identity()))));


--
-- Name: spec_meta; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.spec_meta ENABLE ROW LEVEL SECURITY;

--
-- Name: spec_meta spec_meta_aiadmin; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY spec_meta_aiadmin ON public.spec_meta TO :"schema_owner" USING (true) WITH CHECK (true);


--
-- Name: spec_meta spec_meta_end_user; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY spec_meta_end_user ON public.spec_meta USING ((EXISTS ( SELECT 1
   FROM public.entities e
  WHERE ((e.entity_id = spec_meta.entity_id) AND ((e.entity_type)::text = (spec_meta.entity_type)::text) AND (((e.owned_by_agent)::text = public.current_agent_identity()) OR ((e.visibility)::text = ANY (ARRAY[('SHARED'::character varying)::text, ('PUBLIC'::character varying)::text])))))));


--
-- Name: spec_plan_links; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.spec_plan_links ENABLE ROW LEVEL SECURITY;

--
-- Name: spec_plan_links spl_agent_isolation; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY spl_agent_isolation ON public.spec_plan_links USING ((EXISTS ( SELECT 1
   FROM public.entities e
  WHERE ((e.entity_id = spec_plan_links.spec_id) AND (((e.visibility)::text = ANY (ARRAY[('SHARED'::character varying)::text, ('PUBLIC'::character varying)::text])) OR (((e.visibility)::text = 'PRIVATE'::text) AND ((e.owned_by_agent)::text = public.current_agent_identity())))))));


--
-- Name: task_plans; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.task_plans ENABLE ROW LEVEL SECURITY;

--
-- Name: task_steps; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.task_steps ENABLE ROW LEVEL SECURITY;

--
-- Name: workspace_context wc_agent_isolation; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY wc_agent_isolation ON public.workspace_context USING ((EXISTS ( SELECT 1
   FROM public.workspaces w
  WHERE ((w.workspace_id = workspace_context.workspace_id) AND (((w.isolation_mode)::text = 'SHARED'::text) OR ((w.current_agent_id)::text = public.current_agent_identity()))))));


--
-- Name: workspace_context_audit wca_aiadmin; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY wca_aiadmin ON public.workspace_context_audit TO :"schema_owner" USING (true) WITH CHECK (true);


--
-- Name: workspace_context; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.workspace_context ENABLE ROW LEVEL SECURITY;

--
-- Name: workspace_context_audit; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.workspace_context_audit ENABLE ROW LEVEL SECURITY;

--
-- Name: workspace_tasks; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.workspace_tasks ENABLE ROW LEVEL SECURITY;

--
-- Name: workspaces; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.workspaces ENABLE ROW LEVEL SECURITY;

--
-- Name: workspaces ws_agent_isolation; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY ws_agent_isolation ON public.workspaces USING ((((isolation_mode)::text = 'SHARED'::text) OR ((owner_user_id)::text = public.current_agent_identity()) OR ((current_agent_id)::text = public.current_agent_identity())));


--
-- Name: workspace_tasks wt_agent_isolation; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY wt_agent_isolation ON public.workspace_tasks USING ((EXISTS ( SELECT 1
   FROM public.workspaces w
  WHERE ((w.workspace_id = workspace_tasks.workspace_id) AND (((w.isolation_mode)::text = 'SHARED'::text) OR ((w.current_agent_id)::text = public.current_agent_identity()))))));


-- ============================================================================
-- Loop Engineering Tables [NEW v3.7.5]
-- ============================================================================

-- Add LOOP_DEFINITION to entities type constraint
ALTER TABLE public.entities DROP CONSTRAINT IF EXISTS ck_entities_type;
ALTER TABLE public.entities ADD CONSTRAINT ck_entities_type
    CHECK (entity_type IN ('MEMORY','KNOWLEDGE','TASK_OUTPUT','EXPERIENCE','HARNESS_TEMPLATE','SPEC','SKILL','LOOP_DEFINITION','OTHER'));

-- 24. loop_meta (sidecar to entities, like harness_meta)
CREATE TABLE IF NOT EXISTS public.loop_meta (
    entity_id           BIGINT       NOT NULL,
    entity_type         VARCHAR(32)  DEFAULT 'LOOP_DEFINITION' NOT NULL,
    loop_version        VARCHAR(32)  DEFAULT '1.0' NOT NULL,
    goal_definition     JSONB        NOT NULL,
    stop_conditions     JSONB        NOT NULL,
    evaluation_config   JSONB        NOT NULL,
    trigger_config      JSONB,
    harness_template_id BIGINT,
    workspace_id        BIGINT,
    branch_id           BIGINT,
    spec_id             BIGINT,
    parent_loop_id      BIGINT,
    collab_group_id     BIGINT,
    CONSTRAINT pk_loop_meta PRIMARY KEY (entity_id, entity_type),
    CONSTRAINT fk_lm_entity FOREIGN KEY (entity_id, entity_type) REFERENCES public.entities(entity_id, entity_type) ON DELETE CASCADE,
    CONSTRAINT fk_lm_collab FOREIGN KEY (collab_group_id) REFERENCES public.collab_groups(group_id),
    CONSTRAINT ck_lm_entity_type CHECK (entity_type = 'LOOP_DEFINITION')
);

-- 25. loop_runs (partitioned by LIST(status) like task_plans)
CREATE TABLE IF NOT EXISTS public.loop_runs (
    run_id           BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    loop_id          BIGINT       NOT NULL,
    agent_id         VARCHAR(64)  NOT NULL,
    trigger_type     VARCHAR(32)  DEFAULT 'MANUAL' NOT NULL,
    trigger_source   VARCHAR(256),
    status           VARCHAR(30)  DEFAULT 'PENDING' NOT NULL,
    iteration_count  INTEGER      DEFAULT 0 NOT NULL,
    total_tokens     BIGINT       DEFAULT 0 NOT NULL,
    final_result     VARCHAR(4000),
    error_message    VARCHAR(2000),
    parent_run_id    BIGINT,
    started_at       TIMESTAMP    DEFAULT CURRENT_TIMESTAMP NOT NULL,
    completed_at     TIMESTAMP,
    CONSTRAINT fk_lr_agent FOREIGN KEY (agent_id) REFERENCES public.agent_registry(agent_id),
    CONSTRAINT fk_lr_parent_run FOREIGN KEY (parent_run_id) REFERENCES public.loop_runs(run_id),
    CONSTRAINT ck_lr_status CHECK (status IN ('PENDING','RUNNING','PAUSED','COMPLETED','STOPPED','FAILED','TIMEOUT')),
    CONSTRAINT ck_lr_trigger CHECK (trigger_type IN ('MANUAL','SCHEDULE','EVENT','HOOK'))
);

CREATE INDEX IF NOT EXISTS idx_lr_loop ON public.loop_runs(loop_id);
CREATE INDEX IF NOT EXISTS idx_lr_agent ON public.loop_runs(agent_id);
CREATE INDEX IF NOT EXISTS idx_lr_status ON public.loop_runs(status);
CREATE INDEX IF NOT EXISTS idx_lr_parent_run ON public.loop_runs(parent_run_id);

-- 26. loop_iterations (FK to loop_runs, like task_steps to task_plans)
CREATE TABLE IF NOT EXISTS public.loop_iterations (
    iteration_id       BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    run_id             BIGINT       NOT NULL,
    iteration_order    INTEGER      NOT NULL,
    plan_data          JSONB,
    actions            JSONB,
    observations       JSONB,
    evaluation_result  JSONB,
    evaluation_passed  VARCHAR(1)   DEFAULT 'N' NOT NULL,
    adjustment         JSONB,
    token_usage        BIGINT       DEFAULT 0 NOT NULL,
    started_at         TIMESTAMP    DEFAULT CURRENT_TIMESTAMP NOT NULL,
    completed_at       TIMESTAMP,
    CONSTRAINT fk_li_run FOREIGN KEY (run_id) REFERENCES public.loop_runs(run_id) ON DELETE CASCADE,
    CONSTRAINT ck_li_passed CHECK (evaluation_passed IN ('Y','N'))
);

CREATE INDEX IF NOT EXISTS idx_li_run ON public.loop_iterations(run_id);
CREATE INDEX IF NOT EXISTS idx_li_order ON public.loop_iterations(iteration_order);

-- 27. loop_hooks (non-partitioned, like context_branches)
CREATE TABLE IF NOT EXISTS public.loop_hooks (
    hook_id     BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    loop_id     BIGINT       NOT NULL,
    hook_event  VARCHAR(32)  NOT NULL,
    hook_type   VARCHAR(32)  NOT NULL,
    hook_config JSONB,
    priority    INTEGER      DEFAULT 5 NOT NULL,
    enabled     VARCHAR(1)   DEFAULT 'Y' NOT NULL,
    created_at  TIMESTAMP    DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT ck_lh_event CHECK (hook_event IN ('PRE_RUN','POST_ITERATION','ON_STOP','ON_FAIL','ON_TIMEOUT','ON_START')),
    CONSTRAINT ck_lh_type CHECK (hook_type IN ('WEBHOOK','SCRIPT','NOTIFICATION','LOG','MCP_CALL')),
    CONSTRAINT ck_lh_enabled CHECK (enabled IN ('Y','N')),
    CONSTRAINT ck_lh_priority CHECK (priority BETWEEN 1 AND 10)
);

CREATE INDEX IF NOT EXISTS idx_lh_loop ON public.loop_hooks(loop_id);

-- 27b. task_loop_binding
CREATE TABLE IF NOT EXISTS public.task_loop_binding (
    binding_id BIGSERIAL PRIMARY KEY,
    step_id BIGINT NOT NULL REFERENCES public.task_steps(step_id),
    loop_id BIGINT NOT NULL,
    binding_type VARCHAR(20) DEFAULT 'COMPLETION',
    auto_start VARCHAR(1) DEFAULT 'N',
    created_at TIMESTAMP DEFAULT NOW(),
    CONSTRAINT ck_tlb_type CHECK (binding_type IN ('COMPLETION','VALIDATION')),
    CONSTRAINT ck_tlb_auto CHECK (auto_start IN ('Y','N'))
);

CREATE INDEX IF NOT EXISTS idx_tlb_step ON public.task_loop_binding(step_id);
CREATE INDEX IF NOT EXISTS idx_tlb_loop ON public.task_loop_binding(loop_id);

-- 28. loop_audit [ENT-ONLY v3.7.5] - audit trail for loop lifecycle actions
CREATE TABLE IF NOT EXISTS public.loop_audit (
    audit_id        BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    loop_id         BIGINT,
    run_id          BIGINT,
    action_type     VARCHAR(32) NOT NULL,
    action_by       VARCHAR(64),
    collab_group_id BIGINT,
    action_detail   JSONB,
    created_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP NOT NULL,
    -- loop_id references loop_meta(entity_id) but FK omitted because entities is partitioned with composite PK
    -- loop_id references run_id in loop_runs
    CONSTRAINT fk_la_run FOREIGN KEY (run_id) REFERENCES public.loop_runs(run_id) ON DELETE SET NULL,
    CONSTRAINT fk_la_collab FOREIGN KEY (collab_group_id) REFERENCES public.collab_groups(group_id) ON DELETE SET NULL,
    CONSTRAINT ck_la_action CHECK (action_type IN ('CREATE','UPDATE','DELETE','START_RUN','PAUSE_RUN','RESUME_RUN','STOP_RUN','RECORD_ITERATION','ADD_HOOK','REMOVE_HOOK','TIMEOUT','CLEANUP'))
);
CREATE INDEX IF NOT EXISTS idx_la_loop ON public.loop_audit(loop_id);
CREATE INDEX IF NOT EXISTS idx_la_run ON public.loop_audit(run_id);
CREATE INDEX IF NOT EXISTS idx_la_created ON public.loop_audit(created_at);
CREATE INDEX IF NOT EXISTS idx_la_collab ON public.loop_audit(collab_group_id);
ALTER TABLE public.loop_audit ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS la_owner_all ON public.loop_audit;
CREATE POLICY la_owner_all ON public.loop_audit FOR ALL USING (current_user = :'schema_owner');

-- RLS Policies for Loop tables
ALTER TABLE public.loop_meta ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.loop_runs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.loop_iterations ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.loop_hooks ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS lm_agent_isolation ON public.loop_meta;
CREATE POLICY lm_agent_isolation ON public.loop_meta
    USING (EXISTS (
        SELECT 1 FROM public.entities e
        WHERE e.entity_id = loop_meta.entity_id
        AND (e.owned_by_agent = public.current_agent_identity()
             OR e.visibility IN ('SHARED','PUBLIC'))
    ));

DROP POLICY IF EXISTS lr_agent_isolation ON public.loop_runs;
CREATE POLICY lr_agent_isolation ON public.loop_runs
    USING (agent_id = public.current_agent_identity()
           OR EXISTS (
               SELECT 1 FROM public.entities e
               JOIN public.loop_meta m ON e.entity_id = m.entity_id
               WHERE e.entity_id = loop_runs.loop_id
               AND e.visibility IN ('SHARED','PUBLIC')
           ));

DROP POLICY IF EXISTS li_agent_isolation ON public.loop_iterations;
CREATE POLICY li_agent_isolation ON public.loop_iterations
    USING (EXISTS (
        SELECT 1 FROM public.loop_runs r
        WHERE r.run_id = loop_iterations.run_id
        AND (r.agent_id = public.current_agent_identity()
             OR EXISTS (
                 SELECT 1 FROM public.entities e
                 JOIN public.loop_meta m ON e.entity_id = m.entity_id
                 WHERE e.entity_id = r.loop_id AND e.visibility IN ('SHARED','PUBLIC')
             ))
    ));

DROP POLICY IF EXISTS lh_agent_isolation ON public.loop_hooks;
CREATE POLICY lh_agent_isolation ON public.loop_hooks
    USING (EXISTS (
        SELECT 1 FROM public.entities e
        WHERE e.entity_id = loop_hooks.loop_id
        AND (e.owned_by_agent = public.current_agent_identity()
             OR e.visibility IN ('SHARED','PUBLIC'))
    ));

-- Allow aiadmin full access
DROP POLICY IF EXISTS lm_owner_all ON public.loop_meta;
CREATE POLICY lm_owner_all ON public.loop_meta FOR ALL USING (current_user = :'schema_owner');
DROP POLICY IF EXISTS lr_owner_all ON public.loop_runs;
CREATE POLICY lr_owner_all ON public.loop_runs FOR ALL USING (current_user = :'schema_owner');
DROP POLICY IF EXISTS li_owner_all ON public.loop_iterations;
CREATE POLICY li_owner_all ON public.loop_iterations FOR ALL USING (current_user = :'schema_owner');
DROP POLICY IF EXISTS lh_owner_all ON public.loop_hooks;
CREATE POLICY lh_owner_all ON public.loop_hooks FOR ALL USING (current_user = :'schema_owner');

CREATE INDEX IF NOT EXISTS idx_lm_spec ON public.loop_meta(spec_id);
CREATE INDEX IF NOT EXISTS idx_lm_parent_loop ON public.loop_meta(parent_loop_id);
CREATE INDEX IF NOT EXISTS idx_lm_collab ON public.loop_meta(collab_group_id);
CREATE INDEX IF NOT EXISTS idx_ts_loop ON public.task_steps(loop_id);
CREATE INDEX IF NOT EXISTS idx_ts_completion ON public.task_steps(step_completion_type);


--
-- PostgreSQL database dump complete
--

\unrestrict 76Wp7adbaBBB9zy9rLASF86x1AU573WukoerTf6PVwr4lSpRYkaX6XhZf6NLLFa


-- v3.7.5 Extensions
-- v3.7.5 Extensions: Agent Communication, Orchestration, Events, Observability, Tools
-- ============================================================

-- D5: Add TRACE_ID columns for distributed tracing
SET search_path TO public;
ALTER TABLE AGENT_SESSION ADD COLUMN IF NOT EXISTS TRACE_ID VARCHAR(64);


ALTER TABLE TASK_PLANS ADD COLUMN IF NOT EXISTS TRACE_ID VARCHAR(64);


ALTER TABLE LOOP_RUNS ADD COLUMN IF NOT EXISTS TRACE_ID VARCHAR(64);


ALTER TABLE TASK_TOOL_CALLS ADD COLUMN IF NOT EXISTS TRACE_ID VARCHAR(64);
ALTER TABLE TASK_TOOL_CALLS ADD COLUMN IF NOT EXISTS PARENT_TOOL_CALL_ID BIGINT REFERENCES TASK_TOOL_CALLS(CALL_ID);
CREATE INDEX IF NOT EXISTS IDX_TTC_TRACE ON TASK_TOOL_CALLS(TRACE_ID);
CREATE INDEX IF NOT EXISTS IDX_TTC_PARENT ON TASK_TOOL_CALLS(PARENT_TOOL_CALL_ID);

ALTER TABLE ENTITY_ACCESS_LOG ADD COLUMN IF NOT EXISTS TRACE_ID VARCHAR(64);
ALTER TABLE ENTITY_ACCESS_LOG ADD COLUMN IF NOT EXISTS DURATION_MS BIGINT;


ALTER TABLE WORKSPACE_CONTEXT ADD COLUMN IF NOT EXISTS TRACE_ID VARCHAR(64);

-- D6: Extend HARNESS_META with tool registry columns
ALTER TABLE HARNESS_META ADD COLUMN IF NOT EXISTS TOOL_SOURCE VARCHAR(32);
ALTER TABLE HARNESS_META ADD COLUMN IF NOT EXISTS TOOL_NAMESPACE VARCHAR(64);
ALTER TABLE HARNESS_META ADD COLUMN IF NOT EXISTS TOOL_VERSION VARCHAR(32);
ALTER TABLE HARNESS_META ADD COLUMN IF NOT EXISTS INPUT_SCHEMA JSONB;
ALTER TABLE HARNESS_META ADD COLUMN IF NOT EXISTS OUTPUT_SCHEMA JSONB;
ALTER TABLE HARNESS_META ADD COLUMN IF NOT EXISTS TOOL_ENABLED VARCHAR(1) DEFAULT 'Y';
CREATE INDEX IF NOT EXISTS IDX_HM_NS ON HARNESS_META(TOOL_NAMESPACE);
CREATE INDEX IF NOT EXISTS IDX_HM_SOURCE ON HARNESS_META(TOOL_SOURCE);

-- ============================================================
-- 35. COLLAB_MESSAGES (Non-Partitioned) [NEW v3.7.5]
-- ============================================================

CREATE TABLE COLLAB_MESSAGES (
    MESSAGE_ID           VARCHAR(64)   PRIMARY KEY,
    GROUP_ID             BIGINT        NOT NULL,
    SENDER_AGENT_ID      VARCHAR(64)   NOT NULL,
    RECEIVER_AGENT_ID    VARCHAR(64),
    PARENT_MESSAGE_ID    VARCHAR(64),
    THREAD_ID            VARCHAR(64),
    SUBJECT              VARCHAR(500),
    BODY                 TEXT           NOT NULL,
    MESSAGE_TYPE         VARCHAR(32)   DEFAULT 'TEXT' NOT NULL,
    PRIORITY             VARCHAR(16)   DEFAULT 'NORMAL' NOT NULL,
    STATUS               VARCHAR(16)   DEFAULT 'SENT' NOT NULL,
    ATTACHMENT_ENTITY_ID BIGINT,
    READ_AT              TIMESTAMP,
    CREATED_AT           TIMESTAMP      DEFAULT NOW() NOT NULL,
    CONSTRAINT FK_CM_GROUP FOREIGN KEY (GROUP_ID) REFERENCES COLLAB_GROUPS(GROUP_ID) ON DELETE CASCADE,
    CONSTRAINT FK_CM_SENDER FOREIGN KEY (SENDER_AGENT_ID) REFERENCES AGENT_REGISTRY(AGENT_ID),
    CONSTRAINT FK_CM_RECEIVER FOREIGN KEY (RECEIVER_AGENT_ID) REFERENCES AGENT_REGISTRY(AGENT_ID),
    CONSTRAINT FK_CM_PARENT FOREIGN KEY (PARENT_MESSAGE_ID) REFERENCES COLLAB_MESSAGES(MESSAGE_ID) ON DELETE SET NULL,
    CONSTRAINT FK_CM_THREAD FOREIGN KEY (THREAD_ID) REFERENCES COLLAB_MESSAGES(MESSAGE_ID) ON DELETE SET NULL,
    CONSTRAINT CK_CM_TYPE CHECK (MESSAGE_TYPE IN ('TEXT','QUERY','RESPONSE','ALERT','NOTIFICATION','COMMAND','REPORT')),
    CONSTRAINT CK_CM_PRIORITY CHECK (PRIORITY IN ('LOW','NORMAL','HIGH','URGENT')),
    CONSTRAINT CK_CM_STATUS CHECK (STATUS IN ('SENT','DELIVERED','READ','DELETED'))
);
CREATE INDEX IDX_CM_GROUP ON COLLAB_MESSAGES(GROUP_ID, CREATED_AT DESC);
CREATE INDEX IDX_CM_RECEIVER ON COLLAB_MESSAGES(RECEIVER_AGENT_ID, STATUS, CREATED_AT DESC);
CREATE INDEX IDX_CM_SENDER ON COLLAB_MESSAGES(SENDER_AGENT_ID, CREATED_AT DESC);
CREATE INDEX IDX_CM_THREAD ON COLLAB_MESSAGES(THREAD_ID, CREATED_AT);

-- ============================================================
-- 36. STEP_RETRY_POLICY (Non-Partitioned) [NEW v3.7.5]
-- ============================================================

CREATE TABLE STEP_RETRY_POLICY (
    POLICY_ID          VARCHAR(64)  PRIMARY KEY,
    STEP_ID           BIGINT       NOT NULL,
    MAX_RETRIES        INTEGER   DEFAULT 3,
    BACKOFF_SECONDS    INTEGER   DEFAULT 5,
    BACKOFF_MULTIPLIER NUMERIC(3,1)   DEFAULT 2.0,
    TIMEOUT_SECONDS    BIGINT,
    FALLBACK_ACTION    VARCHAR(32)  DEFAULT 'FAIL',
    RETRY_COUNT        INTEGER   DEFAULT 0,
    LAST_RETRY_AT      TIMESTAMP,
    CREATED_AT         TIMESTAMP     DEFAULT NOW() NOT NULL,
    CONSTRAINT FK_SRP_STEP FOREIGN KEY (STEP_ID) REFERENCES TASK_STEPS(STEP_ID) ON DELETE CASCADE,
    CONSTRAINT CK_SRP_FALLBACK CHECK (FALLBACK_ACTION IN ('FAIL','SKIP','USE_CACHED','NOTIFY_COORDINATOR'))
);
CREATE INDEX IDX_SRP_STEP ON STEP_RETRY_POLICY(STEP_ID);

-- ============================================================
-- 37. STEP_EXECUTION_PLAN (Non-Partitioned) [NEW v3.7.5]
-- ============================================================

CREATE TABLE STEP_EXECUTION_PLAN (
    PLAN_ID            VARCHAR(64)  PRIMARY KEY,
    ROOT_PLAN_ID       BIGINT       NOT NULL,
    STEP_GROUP_ID      INTEGER,
    STEP_ORDER         INTEGER   NOT NULL,
    STEP_ID            BIGINT       NOT NULL,
    PARENT_STEP_ID     BIGINT,
    PARALLEL_GROUP     INTEGER,
    STATUS             VARCHAR(16)  DEFAULT 'PENDING',
    ASSIGNED_AGENT_ID  VARCHAR(64),
    STARTED_AT         TIMESTAMP,
    COMPLETED_AT       TIMESTAMP,
    CONSTRAINT FK_SEP_STEP FOREIGN KEY (STEP_ID) REFERENCES TASK_STEPS(STEP_ID),
    CONSTRAINT FK_SEP_AGENT FOREIGN KEY (ASSIGNED_AGENT_ID) REFERENCES AGENT_REGISTRY(AGENT_ID),
    CONSTRAINT CK_SEP_STATUS CHECK (STATUS IN ('PENDING','RUNNING','COMPLETED','FAILED','SKIPPED','BLOCKED'))
);
CREATE INDEX IDX_SEP_PLAN ON STEP_EXECUTION_PLAN(ROOT_PLAN_ID, STEP_ORDER);
CREATE INDEX IDX_SEP_STATUS ON STEP_EXECUTION_PLAN(STATUS);

-- ============================================================
-- 38. EVENT_LOG (Non-Partitioned) [NEW v3.7.5]
-- ============================================================

CREATE TABLE EVENT_LOG (
    EVENT_ID     VARCHAR(64)  PRIMARY KEY,
    EVENT_TYPE   VARCHAR(64)  NOT NULL,
    SOURCE_ID    VARCHAR(64),
    SOURCE_TYPE  VARCHAR(32),
    PAYLOAD      JSONB,
    CREATED_AT   TIMESTAMP     DEFAULT NOW() NOT NULL
);
CREATE INDEX IDX_EL_TYPE ON EVENT_LOG(EVENT_TYPE, CREATED_AT DESC);
CREATE INDEX IDX_EL_SOURCE ON EVENT_LOG(SOURCE_ID, EVENT_TYPE);

-- ============================================================
-- 39. EVENT_SUBSCRIPTIONS (Non-Partitioned) [NEW v3.7.5]
-- ============================================================

CREATE TABLE EVENT_SUBSCRIPTIONS (
    SUB_ID         VARCHAR(64)  PRIMARY KEY,
    AGENT_ID       VARCHAR(64)  NOT NULL,
    EVENT_TYPE     VARCHAR(64)  NOT NULL,
    FILTER_PATTERN VARCHAR(500),
    ENABLED        VARCHAR(1)   DEFAULT 'Y' NOT NULL,
    CREATED_AT     TIMESTAMP     DEFAULT NOW() NOT NULL,
    CONSTRAINT FK_ES_AGENT FOREIGN KEY (AGENT_ID) REFERENCES AGENT_REGISTRY(AGENT_ID),
    CONSTRAINT CK_ES_ENABLED CHECK (ENABLED IN ('Y','N')),
    CONSTRAINT UK_ES_AGENT_EVENT UNIQUE (AGENT_ID, EVENT_TYPE)
);
CREATE INDEX IDX_ES_EVENT ON EVENT_SUBSCRIPTIONS(EVENT_TYPE, ENABLED);

-- ============================================================
-- 40. AGENT_CAPABILITY_INDEX (Non-Partitioned) [NEW v3.7.5]
-- ============================================================

CREATE TABLE AGENT_CAPABILITY_INDEX (
    CAP_ID        VARCHAR(64)  PRIMARY KEY,
    AGENT_ID      VARCHAR(64)  NOT NULL,
    CAPABILITY    VARCHAR(256) NOT NULL,
    CONFIDENCE    NUMERIC(5,4)   DEFAULT 1.0000,
    LAST_VERIFIED_AT TIMESTAMP,
    CREATED_AT    TIMESTAMP     DEFAULT NOW() NOT NULL,
    CONSTRAINT FK_ACI_AGENT FOREIGN KEY (AGENT_ID) REFERENCES AGENT_REGISTRY(AGENT_ID)
);
CREATE INDEX IDX_ACI_CAP ON AGENT_CAPABILITY_INDEX(CAPABILITY);
CREATE INDEX IDX_ACI_AGENT ON AGENT_CAPABILITY_INDEX(AGENT_ID);

-- ============================================================
-- 41. TOOL_REGISTRY (Non-Partitioned) [NEW v3.7.5]
-- ============================================================

CREATE TABLE TOOL_REGISTRY (
    TOOL_ID          VARCHAR(64)  PRIMARY KEY,
    TOOL_NAME        VARCHAR(256) NOT NULL,
    TOOL_NAMESPACE   VARCHAR(64)  NOT NULL,
    TOOL_VERSION     VARCHAR(32),
    DESCRIPTION      VARCHAR(2000),
    INPUT_SCHEMA     JSONB,
    OUTPUT_SCHEMA    JSONB,
    RUNTIME_REQS     JSONB,
    TOOL_TYPE        VARCHAR(32)  DEFAULT 'API',
    STATUS           VARCHAR(16)  DEFAULT 'ACTIVE',
    CALL_COUNT       BIGINT  DEFAULT 0,
    LAST_CALLED_AT   TIMESTAMP,
    CREATED_AT       TIMESTAMP     DEFAULT NOW() NOT NULL,
    UPDATED_AT       TIMESTAMP     DEFAULT NOW() NOT NULL,
    CONSTRAINT UK_TR_NAME UNIQUE (TOOL_NAME, TOOL_VERSION),
    CONSTRAINT CK_TR_TYPE CHECK (TOOL_TYPE IN ('API','FUNCTION','SQL','SCRIPT','WEBHOOK')),
    CONSTRAINT CK_TR_STATUS CHECK (STATUS IN ('ACTIVE','DEPRECATED','RETIRED'))
);
CREATE INDEX IDX_TR_NS ON TOOL_REGISTRY(TOOL_NAMESPACE);
CREATE INDEX IDX_TR_TYPE ON TOOL_REGISTRY(TOOL_TYPE);
CREATE INDEX IDX_TR_STATUS ON TOOL_REGISTRY(STATUS);

-- ============================================================
-- 42. TOOL_CHAINS (Non-Partitioned) [NEW v3.7.5]
-- ============================================================

CREATE TABLE TOOL_CHAINS (
    CHAIN_ID         VARCHAR(64)  PRIMARY KEY,
    CHAIN_NAME       VARCHAR(256) NOT NULL,
    DESCRIPTION      VARCHAR(2000),
    CREATED_BY       VARCHAR(64),
    CREATED_AT       TIMESTAMP     DEFAULT NOW() NOT NULL,
    UPDATED_AT       TIMESTAMP     DEFAULT NOW() NOT NULL
);

-- ============================================================
-- 43. TOOL_CHAIN_STEPS (Non-Partitioned) [NEW v3.7.5]
-- ============================================================

CREATE TABLE TOOL_CHAIN_STEPS (
    CHAIN_STEP_ID    VARCHAR(64)  PRIMARY KEY,
    CHAIN_ID         VARCHAR(64)  NOT NULL,
    STEP_ORDER       INTEGER   NOT NULL,
    TOOL_ID          VARCHAR(64)  NOT NULL,
    INPUT_MAPPING    JSONB,
    OUTPUT_MAPPING   JSONB,
    PARALLEL_GROUP   INTEGER,
    TIMEOUT_SECONDS  BIGINT,
    CONSTRAINT FK_TCS_CHAIN FOREIGN KEY (CHAIN_ID) REFERENCES TOOL_CHAINS(CHAIN_ID) ON DELETE CASCADE,
    CONSTRAINT FK_TCS_TOOL FOREIGN KEY (TOOL_ID) REFERENCES TOOL_REGISTRY(TOOL_ID)
);
CREATE INDEX IDX_TCS_CHAIN ON TOOL_CHAIN_STEPS(CHAIN_ID, STEP_ORDER);

-- ============================================================



-- ============================================================
-- v3.9.0 Extensions: MCP, Human-in-the-Loop Approval, Model Routing
-- ============================================================

-- Add approval columns to STEP_EXECUTION_PLAN
ALTER TABLE STEP_EXECUTION_PLAN ADD COLUMN IF NOT EXISTS REQUIRES_APPROVAL CHAR(1) DEFAULT 'N';
ALTER TABLE STEP_EXECUTION_PLAN ADD COLUMN IF NOT EXISTS APPROVED_BY VARCHAR(64);
ALTER TABLE STEP_EXECUTION_PLAN ADD COLUMN IF NOT EXISTS APPROVED_AT TIMESTAMP;

-- Add approval column to LOOP_META
ALTER TABLE LOOP_META ADD COLUMN IF NOT EXISTS REQUIRE_APPROVAL CHAR(1) DEFAULT 'N';

-- Add approval column to TOOL_REGISTRY
ALTER TABLE TOOL_REGISTRY ADD COLUMN IF NOT EXISTS REQUIRES_APPROVAL CHAR(1) DEFAULT 'N';

-- 44. APPROVAL_REQUESTS [NEW v3.9.0]
CREATE TABLE IF NOT EXISTS APPROVAL_REQUESTS (
    APPROVAL_ID      VARCHAR(64)   PRIMARY KEY,
    ENTITY_TYPE      VARCHAR(32)   NOT NULL,
    ENTITY_ID        VARCHAR(64)   NOT NULL,
    REQUESTED_BY     VARCHAR(64)   NOT NULL,
    APPROVAL_STATUS  VARCHAR(16)   DEFAULT 'PENDING' NOT NULL,
    APPROVED_BY      VARCHAR(64),
    APPROVED_AT      TIMESTAMP,
    REJECT_REASON    VARCHAR(500),
    CREATED_AT       TIMESTAMP     DEFAULT NOW() NOT NULL,
    CONSTRAINT CK_AR_STATUS CHECK (APPROVAL_STATUS IN ('PENDING','APPROVED','REJECTED')),
    CONSTRAINT CK_AR_ENTITY CHECK (ENTITY_TYPE IN ('STEP','LOOP','TOOL'))
);
CREATE INDEX IF NOT EXISTS IDX_AR_STATUS ON APPROVAL_REQUESTS(APPROVAL_STATUS, CREATED_AT DESC);
CREATE INDEX IF NOT EXISTS IDX_AR_ENTITY ON APPROVAL_REQUESTS(ENTITY_TYPE, ENTITY_ID);

-- v3.10.0: Trust configuration
INSERT INTO system_config (config_key, config_value, description) VALUES ('trust_success_delta', '0.1', 'Trust increase on task success') ON CONFLICT DO NOTHING;
INSERT INTO system_config (config_key, config_value, description) VALUES ('trust_failure_delta', '0.15', 'Trust decrease on task failure') ON CONFLICT DO NOTHING;
INSERT INTO system_config (config_key, config_value, description) VALUES ('trust_min_threshold', '0.3', 'Min trust for task delegation') ON CONFLICT DO NOTHING;
INSERT INTO system_config (config_key, config_value, description) VALUES ('trust_max_value', '1.0', 'Max trust value') ON CONFLICT DO NOTHING;
INSERT INTO system_config (config_key, config_value, description) VALUES ('trust_initial_coordinator', '0.5', 'Initial trust to group coordinator') ON CONFLICT DO NOTHING;
INSERT INTO system_config (config_key, config_value, description) VALUES ('trust_initial_member', '0.3', 'Initial trust to other group members') ON CONFLICT DO NOTHING;
