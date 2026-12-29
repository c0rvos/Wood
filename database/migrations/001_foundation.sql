-- Apply once as project administrator. API requests always use the signed-in user's JWT.
begin;
create table public.wood_conversations (
  user_id uuid not null default auth.uid() references auth.users on delete cascade,
  id uuid not null,
  title text not null check (length(title) between 1 and 100),
  revision integer not null default 0 check (revision >= 0),
  updated_at timestamptz not null default now(),
  primary key (user_id,id)
);
create index wood_recent on public.wood_conversations(user_id,updated_at desc,id);
create table public.wood_messages (
  user_id uuid not null default auth.uid(),
  conversation_id uuid not null,
  seq integer not null check (seq > 0),
  turn_id uuid not null,
  question text not null check (length(question) between 1 and 8000),
  answer text not null check (length(answer) between 1 and 131072),
  provider text not null check (length(provider) <= 32),
  label text not null check (length(label) <= 200),
  created_at timestamptz not null default now(),
  primary key (user_id,conversation_id,seq),
  unique (user_id,conversation_id,turn_id),
  foreign key (user_id,conversation_id) references public.wood_conversations on delete cascade
);
create table public.wood_settings (
  user_id uuid primary key default auth.uid() references auth.users on delete cascade,
  profile jsonb not null check(jsonb_typeof(profile)='object' and octet_length(profile::text)<20000)
);
create table public.wood_usage (
  user_id uuid not null default auth.uid() references auth.users on delete cascade,
  id uuid not null default gen_random_uuid(),
  created_at timestamptz not null default now(),
  provider text not null,
  model text not null,
  status text not null,
  elapsed_ms integer not null check(elapsed_ms>=0),
  input_tokens integer,
  output_tokens integer,
  primary key(user_id,id)
);
create index wood_recent_usage on public.wood_usage(user_id,created_at desc);

do $$
declare t text;
begin
  foreach t in array array['wood_conversations','wood_messages','wood_settings','wood_usage'] loop
    execute format('alter table public.%I enable row level security',t);
    execute format('revoke all on public.%I from public,anon,authenticated',t);
    execute format('grant select, insert on public.%I to authenticated',t);
    execute format('create policy own_rows on public.%I for all to authenticated
      using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id)',t);
  end loop;
end $$;
grant update,delete on public.wood_conversations to authenticated;
grant update on public.wood_settings to authenticated;

-- One transaction for the revision check and both sides of each completed exchange.
create function public.wood_append(p_id uuid, p_expected integer, p_turns jsonb)
returns integer language plpgsql security invoker set search_path = '' as $$
declare
  n integer;
  owner uuid := auth.uid();
  item jsonb;
begin
  if owner is null or p_id is null or p_expected is null or p_expected < 0
     or p_turns is null or jsonb_array_length(p_turns) not between 1 and 100 then
    raise exception 'Invalid batch';
  end if;
  if p_expected = 0 then
    insert into public.wood_conversations(user_id,id,title)
    values (owner,p_id,left(p_turns->0->>'question',100)) on conflict do nothing;
  end if;
  select revision into n from public.wood_conversations
    where user_id=owner and id=p_id for update;
  if n is null then raise sqlstate 'PT409' using message='Deleted conversation'; end if;
  if n <> p_expected then
    if n >= p_expected + jsonb_array_length(p_turns) and not exists (
      select 1 from jsonb_array_elements(p_turns) with ordinality as x(turn,ord)
      left join public.wood_messages m on m.user_id=owner and m.conversation_id=p_id
        and m.seq=p_expected+x.ord and m.turn_id=(x.turn->>'turn_id')::uuid
      where m.seq is null or m.question is distinct from x.turn->>'question'
        or m.answer is distinct from x.turn->>'answer'
        or m.provider is distinct from x.turn->>'provider' or m.label is distinct from x.turn->>'label'
    ) then return p_expected + jsonb_array_length(p_turns); end if;
    raise sqlstate 'PT409' using message='Stale conversation';
  end if;
  for item in select * from jsonb_array_elements(p_turns) loop
    n := n+1;
    insert into public.wood_messages(user_id,conversation_id,seq,turn_id,question,answer,provider,label)
      values(owner,p_id,n,(item->>'turn_id')::uuid,item->>'question',item->>'answer',item->>'provider',item->>'label');
  end loop;
  update public.wood_conversations set revision=n, updated_at=clock_timestamp()
    where user_id=owner and id=p_id;
  return n;
end $$;
revoke all on function public.wood_append(uuid,integer,jsonb) from public,anon;
grant execute on function public.wood_append(uuid,integer,jsonb) to authenticated;
commit;
