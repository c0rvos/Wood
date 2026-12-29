import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { PGlite } from '@electric-sql/pglite'

test('PostgreSQL migration: isolated owners, atomic append, replay, conflicts and deletion',async t=>{
  const db=new PGlite()
  t.after(()=>db.close())
  const alice=crypto.randomUUID(),bob=crypto.randomUUID(),chat=crypto.randomUUID()
  // Reproduce only the Supabase role and verified-identity interface in a test database.
  await db.exec(`create role authenticated; create role anon; create schema auth;
    create table auth.users(id uuid primary key);
    insert into auth.users values ('${alice}'),('${bob}');
    create function auth.uid() returns uuid language sql stable as
      $$select current_setting('request.jwt.claim.sub')::uuid$$;
    grant usage on schema auth to authenticated;`)
  await db.exec(await readFile(new URL('../../database/migrations/001_foundation.sql',import.meta.url),'utf8'))
  await db.exec(`set role authenticated;set request.jwt.claim.sub='${alice}'`)
  const turn = {turn_id:crypto.randomUUID(),question:'Hello',answer:'Hi',provider:'local',label:'Built-in'}
  const append=(expected,turns)=>db.query('select wood_append($1,$2,$3::jsonb) as revision',[chat,expected,JSON.stringify(turns)])
  await append(0,[turn])
  assert.equal((await append(0,[turn])).rows[0].revision,1)
  await assert.rejects(append(0,[{...turn,answer:'replacement'}]),/Stale/)
  await assert.rejects(append(1,[{...turn,turn_id:crypto.randomUUID()},turn]))
  assert.equal((await db.query('select * from wood_messages')).rows.length,1)
  await db.exec(`insert into wood_settings(profile) values('{}');
    insert into wood_usage(provider,model,status,elapsed_ms) values('local','tools','completed',1);
    set request.jwt.claim.sub='${bob}'`)
  for(const name of ['messages','conversations','settings','usage']) {
    assert.equal((await db.query('select * from wood_'+name)).rows.length,0)
  }
  await assert.rejects(db.query("insert into wood_settings(user_id,profile) values($1,'{}')",[alice]),/security/)
  await assert.rejects(append(1,[turn]),/Deleted/)
  await append(0,[turn])
  await db.exec('delete from wood_conversations')
  assert.equal((await db.query('select * from wood_messages')).rows.length,0)
  await db.exec(`set request.jwt.claim.sub='${alice}'`)
  assert.equal((await db.query('select * from wood_messages')).rows.length,1)
})
