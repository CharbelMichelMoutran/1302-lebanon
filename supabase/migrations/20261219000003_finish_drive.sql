-- One place decides when a drive is complete, called by both the web app (user tapped stop)
-- and the worker (a segment finished processing): whichever happens last closes the drive.
create function finish_drive_if_complete(d uuid) returns void language plpgsql as $$
begin
  if (select finished_at from drives where id = d) is null then return; end if;
  if exists (select 1 from segments where drive_id = d and status not in ('done', 'failed')) then return; end if;
  update drives set
    status = case when exists (select 1 from segments where drive_id = d)
                   and not exists (select 1 from segments where drive_id = d and status = 'done')
                  then 'failed' else 'done' end,
    boards_found = (select count(distinct s.board_id) from sightings s join boards b on b.id = s.board_id
                    where s.drive_id = d and b.visible)
  where id = d;
end $$;
