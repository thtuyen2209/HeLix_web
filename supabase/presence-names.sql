-- HELIX · Tên hiển thị cho người dùng — chạy 1 lần trong Supabase → SQL Editor (chạy SAU presence.sql)
-- Chạy lại nhiều lần vẫn an toàn.

create table if not exists public.helix_profiles (
  email        text primary key,
  display_name text not null check (length(trim(display_name)) between 1 and 30)
);
alter table public.helix_profiles enable row level security;
revoke all on public.helix_profiles from anon, authenticated;
-- (Admin vẫn sửa được tên của bất kỳ ai trong Table Editor → helix_profiles)

-- Mỗi người tự đặt tên của chính mình; gửi chuỗi rỗng để xoá và quay về tên theo email
create or replace function public.helix_set_name(p_name text)
returns void language plpgsql security definer set search_path = public as $$
#variable_conflict use_column
declare
  v text := left(trim(coalesce(p_name,'')), 30);
  e text := coalesce(auth.jwt() ->> 'email','');
begin
  if auth.uid() is null or e = '' then return; end if;
  if v = '' then
    delete from helix_profiles where email = e;
  else
    insert into helix_profiles (email, display_name) values (e, v)
    on conflict (email) do update set display_name = excluded.display_name;
  end if;
end $$;

-- helix_ping trả thêm display_name (đổi kiểu trả về nên phải drop trước)
drop function if exists public.helix_ping(text,text,text,text);
create function public.helix_ping(p_client text, p_page text, p_state text, p_build text)
returns table(client_id text, email text, page text, state text, build text, last_seen timestamptz, display_name text)
language plpgsql security definer set search_path = public as $$
#variable_conflict use_column
begin
  if auth.uid() is null then raise exception 'not authenticated'; end if;
  insert into helix_presence as h (client_id, email, page, state, build, last_seen)
  values (left(p_client,64), coalesce(auth.jwt() ->> 'email',''), left(coalesce(p_page,''),60),
          case when p_state = 'away' then 'away' else 'active' end, left(coalesce(p_build,''),32), now())
  on conflict on constraint helix_presence_pkey do update
    set email = excluded.email, page = excluded.page, state = excluded.state,
        build = excluded.build, last_seen = now()
    where h.email = excluded.email;
  delete from helix_presence h where h.last_seen < now() - interval '1 day';
  return query select h.client_id, h.email, h.page, h.state, h.build, h.last_seen, p.display_name
               from helix_presence h left join helix_profiles p on p.email = h.email
               where h.last_seen > now() - interval '75 seconds'
               order by h.email, h.last_seen desc;
end $$;

revoke all on function public.helix_ping(text,text,text,text) from public, anon;
revoke all on function public.helix_set_name(text) from public, anon;
grant execute on function public.helix_ping(text,text,text,text) to authenticated;
grant execute on function public.helix_set_name(text) to authenticated;
notify pgrst, 'reload schema';
