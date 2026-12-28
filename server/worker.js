// The mailbox for PLAY TOGETHER of Pioneer Tracker. One share = one mailbox: the newest save of the host, and a small note from everybody.
// All of it is locked on the player's own PC with the share code. The code never comes here, so nobody can read it here. Forgotten after 7 days without news.
import { DurableObject } from 'cloudflare:workers'
const BIG = 25 * 1024 * 1024, PIECE = 1024 * 1024, NOTE = 64 * 1024, PEOPLE = 8, KEEP = 7 * 86400e3
const no = (code, text) => new Response(text, { status: code })

export default {
  async fetch(q, env) {
    const m = new URL(q.url).pathname.match(/^\/v1\/([0-9a-f]{32})(\/save|\/note\/[0-9a-f]{12})?$/)
    if (!m) return no(404, 'nothing here')
    const ip = q.headers.get('cf-connecting-ip') || ''
    if (env.LIMIT && !(await env.LIMIT.limit({ key: ip })).success) return no(429, 'too fast')
    return env.BOX.get(env.BOX.idFromName(m[1])).fetch(q)
  }
}

export class Box extends DurableObject {
  constructor(ctx, env) { super(ctx, env); this.sql = ctx.storage.sql }
  tables() {
    this.sql.exec('create table if not exists piece(n integer primary key, b blob); create table if not exists note(who text primary key, at integer, b blob); create table if not exists meta(k text primary key, v text)')
  }
  has() { return this.sql.exec("select count(*) c from sqlite_master where name='meta'").one().c > 0 }
  get(k) { const l = this.sql.exec('select v from meta where k=?', k).toArray(); return l.length ? l[0].v : null }
  set(k, v) { this.sql.exec('insert or replace into meta values(?,?)', k, String(v)) }
  async alarm() { await this.ctx.storage.deleteAll() }

  async fetch(q) {
    const path = new URL(q.url).pathname.split('/'), what = path[3], now = Date.now()
    if (q.method === 'GET') {
      if (!this.has() || !this.get('version')) return no(404, 'no such share')
      if (what === 'save') {
        const l = this.sql.exec('select b from piece order by n').toArray().map(x => new Uint8Array(x.b)), out = new Uint8Array(l.reduce((a, b) => a + b.length, 0)); let at = 0
        for (const b of l) { out.set(b, at); at += b.length }
        return new Response(out, { headers: { 'x-version': this.get('version') } })
      }
      const notes = this.sql.exec('select who, at, b from note').toArray().map(x => ({ who: x.who, age: now - x.at, b: btoa(String.fromCharCode(...new Uint8Array(x.b))) }))
      return Response.json({ version: this.get('version'), age: now - Number(this.get('made')), notes })
    }
    const hash = async t => [...new Uint8Array(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(t)))].map(b => b.toString(16).padStart(2, '0')).join('')
    const key = await hash(q.headers.get('x-owner') || '')
    if (q.method === 'DELETE') {
      if (!this.has() || this.get('owner') !== key) return no(403, 'not yours')
      await this.ctx.storage.deleteAlarm(); await this.ctx.storage.deleteAll(); return no(200, 'gone')
    }
    if (q.method !== 'PUT') return no(405, 'no')
    const most = what === 'save' ? BIG : NOTE
    if (Number(q.headers.get('content-length') || 0) > most) return no(413, 'too big')
    if (what === 'save') {
      if (!q.headers.get('x-owner')) return no(403, 'who are you')
      if (this.has() && this.get('owner') && this.get('owner') !== key) return no(403, 'not yours')
      if (this.has() && now - Number(this.get('at') || 0) < 15000) return no(429, 'too fast')
      const b = new Uint8Array(await q.arrayBuffer()); if (!b.length || b.length > most) return no(413, 'too big')
      this.tables()
      this.ctx.storage.transactionSync(() => {
        this.sql.exec('delete from piece')
        for (let i = 0; i * PIECE < b.length; i++) this.sql.exec('insert into piece values(?,?)', i, b.slice(i * PIECE, (i + 1) * PIECE).buffer)
        this.set('owner', key); this.set('at', now); this.set('made', now - Math.max(0, Math.min(864e5 * 365, 1000 * Number(q.headers.get('x-old')) || 0))); this.set('version', now)
      })
    } else if (what === 'note') {
      if (!this.has() || !this.get('version')) return no(404, 'no such share')
      const b = new Uint8Array(await q.arrayBuffer()); if (b.length > most) return no(413, 'too big')
      const who = path[4]
      if (!this.sql.exec('select 1 from note where who=?', who).toArray().length && this.sql.exec('select count(*) c from note').one().c >= PEOPLE) return no(409, 'full')
      this.sql.exec('insert or replace into note values(?,?,?)', who, now, b.buffer)
    } else return no(404, 'nothing here')
    await this.ctx.storage.setAlarm(now + KEEP)
    return no(200, 'ok')
  }
}
