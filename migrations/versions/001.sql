CREATE TABLE customers(
 id text PRIMARY KEY, name text NOT NULL, phone text UNIQUE NOT NULL CHECK(phone LIKE 'MOCK-%'),
 address text NOT NULL, do_not_call boolean NOT NULL DEFAULT false, created_at timestamptz DEFAULT now());
CREATE TABLE technicians(id text PRIMARY KEY, name text NOT NULL, created_at timestamptz DEFAULT now());
CREATE TABLE technician_skills(
 technician_id text REFERENCES technicians, appliance text, PRIMARY KEY(technician_id,appliance));
CREATE TABLE slot_config(
 slot text PRIMARY KEY, starts time NOT NULL, ends time NOT NULL, CHECK(starts < ends),
 EXCLUDE USING gist (tsrange(date '2000-01-01'+starts,date '2000-01-01'+ends,'[)') WITH &&));
CREATE TABLE technician_availability(
 technician_id text REFERENCES technicians, day date, slot text REFERENCES slot_config,
 PRIMARY KEY(technician_id,day,slot));
CREATE TABLE visits(
 id text PRIMARY KEY, customer_id text NOT NULL REFERENCES customers, day date NOT NULL, appliance text NOT NULL,
 status text NOT NULL DEFAULT 'booked' CHECK(status IN ('booked','confirmed','rescheduled','cancelled','review','clarifying','replacement')),
 created_at timestamptz DEFAULT now(), UNIQUE(customer_id,day), UNIQUE(id,day,appliance));
CREATE INDEX visits_date ON visits(day,status);
CREATE TABLE waiting_list(
 customer_id text REFERENCES customers, day date, rank integer NOT NULL CHECK(rank>0), appliance text NOT NULL,
 accepted_slots text[] NOT NULL, booked_visit text UNIQUE REFERENCES visits, created_at timestamptz DEFAULT now(),
 PRIMARY KEY(customer_id,day), UNIQUE(day,rank));
CREATE TABLE schedule(
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, technician_id text NOT NULL, day date NOT NULL,
 slot text NOT NULL, visit_id text NOT NULL, appliance text NOT NULL,
 active boolean DEFAULT true NOT NULL, reason text NOT NULL, created_at timestamptz DEFAULT now(),
 FOREIGN KEY(technician_id,day,slot) REFERENCES technician_availability,
 FOREIGN KEY(technician_id,appliance) REFERENCES technician_skills,
 FOREIGN KEY(visit_id,day,appliance) REFERENCES visits(id,day,appliance));
CREATE UNIQUE INDEX active_technician_slot ON schedule(technician_id,day,slot) WHERE active;
CREATE UNIQUE INDEX active_visit ON schedule(visit_id) WHERE active;
CREATE TABLE call_responses(
 event_id text PRIMARY KEY, visit_id text NOT NULL REFERENCES visits, thread_id text NOT NULL,
 kind text NOT NULL, input text, call_status text NOT NULL, intent text, reason text NOT NULL,
 retry_at timestamptz, created_at timestamptz DEFAULT now());
CREATE INDEX calls_visit ON call_responses(visit_id,created_at);
CREATE INDEX calls_pending ON call_responses(retry_at) WHERE retry_at IS NOT NULL;
CREATE TABLE human_handoffs(
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, visit_id text NOT NULL REFERENCES visits, thread_id text NOT NULL,
 reason text NOT NULL, urgency text NOT NULL, resolution text, created_at timestamptz DEFAULT now(), resolved_at timestamptz);
CREATE UNIQUE INDEX open_review ON human_handoffs(visit_id) WHERE resolved_at IS NULL;
CREATE TABLE events(
 event_id text PRIMARY KEY REFERENCES call_responses, visit_id text REFERENCES visits,
 request jsonb NOT NULL, payload jsonb NOT NULL, delivered boolean DEFAULT false NOT NULL, created_at timestamptz DEFAULT now());
CREATE INDEX undelivered ON events(created_at) WHERE NOT delivered;
CREATE INDEX history ON events(visit_id,created_at DESC);
CREATE TABLE results(day date, case_id int, report jsonb NOT NULL, PRIMARY KEY(day,case_id));
