-- The radar's own daily selection (longshot cap, reserved Dutch slots) is what "Vandaag" shows.
alter table cos.opportunities add column selected_run text;
alter table cos.opportunities add column selected_at timestamptz;
create index opportunities_selected on cos.opportunities (selected_at desc);
