-- HELIX · 27SS Fabric Control — Supabase schema
-- Chạy toàn bộ file này 1 lần trong: Supabase → SQL Editor → New query → Run

create table if not exists public.helix_state (
  key        text primary key,            -- ví dụ: META, DATA/SPL, DATA/PO, SPI ...
  value      jsonb       not null,
  version    integer     not null default 1,   -- khoá lạc quan: tránh 2 người ghi đè nhau
  updated_at timestamptz not null default now(),
  updated_by text
);

alter table public.helix_state enable row level security;

-- Chỉ người đã đăng nhập (authenticated) mới đọc/ghi được. Khách (anon) không thấy gì.
drop policy if exists "helix read"   on public.helix_state;
drop policy if exists "helix insert" on public.helix_state;
drop policy if exists "helix update" on public.helix_state;

create policy "helix read"   on public.helix_state for select to authenticated using (true);
create policy "helix insert" on public.helix_state for insert to authenticated with check (true);
create policy "helix update" on public.helix_state for update to authenticated using (true) with check (true);
-- Cố ý KHÔNG có policy delete.

-- Muốn giới hạn theo danh sách email? Thay "using (true)" / "with check (true)" ở 3 policy trên bằng:
--   (auth.jwt() ->> 'email') in ('a@congty.com', 'b@congty.com')

revoke all on public.helix_state from anon;
grant select, insert, update on public.helix_state to authenticated;

-- Tự ghi lại ai sửa và lúc nào
create or replace function public.helix_touch() returns trigger
language plpgsql as $$
begin
  new.updated_at := now();
  new.updated_by := coalesce(auth.jwt() ->> 'email', '');
  return new;
end $$;

drop trigger if exists helix_touch_trg on public.helix_state;
create trigger helix_touch_trg before insert or update on public.helix_state
  for each row execute function public.helix_touch();
