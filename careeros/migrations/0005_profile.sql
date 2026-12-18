-- The header of the dossier: where you are now and where you are heading. Edited in the app.
insert into cos.settings (key, value) values ('profile', jsonb_build_object(
  'now', 'Your current role · employer',
  'education', 'Your education',
  'next', 'The role you are heading for',
  'pitch', 'One sentence on who you are professionally.'))
on conflict (key) do nothing;
