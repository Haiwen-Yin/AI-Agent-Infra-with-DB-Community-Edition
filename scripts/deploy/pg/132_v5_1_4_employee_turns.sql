CREATE TABLE IF NOT EXISTS cx_employee_turns (conversation_id varchar(64) not null, turn_no bigint not null, execution_id varchar(128) not null, request_digest varchar(64) not null, read_at timestamp, primary key (conversation_id, turn_no), unique (execution_id), check (turn_no>0));
REVOKE ALL ON cx_employee_turns FROM PUBLIC, ai_agent_runtime;
