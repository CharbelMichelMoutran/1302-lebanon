-- The recorder uploads video segments straight from the phone to Storage with tus
-- (resumable: a dropped mobile connection continues instead of restarting). That upload
-- uses the public anon key, so anon needs permission to create objects in 'uploads'.
-- Open upload by link is the agreed v1 trade-off; login replaces it later. Anon can only
-- create objects under drives/<uuid>/, never read, overwrite or delete them.
create policy "anon uploads drive segments" on storage.objects
  for insert to anon
  with check (bucket_id = 'uploads' and (storage.foldername(name))[1] = 'drives');

-- The free plan caps uploads at 50 MB per file, so the recorder cuts 2-minute segments
-- at ~3 Mbit/s (~45 MB). On Pro this can rise and segments can get longer.
update storage.buckets set file_size_limit = 52428800 where id = 'uploads';
