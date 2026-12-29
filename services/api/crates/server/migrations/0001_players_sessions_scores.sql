-- One row per person who has signed in. `issuer` + `subject` is their bjoroy.me ID. Nothing else
-- from the identity provider is stored except a suggested tag; never an email address.
create table players (
    id            uuid primary key,
    issuer        text not null,
    subject       text not null,
    suggested_tag text not null,
    -- Null until the player has chosen one. They are on no leaderboard before that.
    tag           text,
    tag_key       text unique,
    created_at    timestamptz not null default now(),
    unique (issuer, subject),
    check ((tag is null) = (tag_key is null))
);

create table sessions (
    -- SHA-256 of the cookie, so the table alone lets nobody in.
    id            bytea primary key,
    player_id     uuid not null references players on delete cascade,
    -- Encrypted. Null when the identity provider gave none.
    refresh_token bytea,
    checked_at    timestamptz not null default now(),
    expires_at    timestamptz not null
);
create index sessions_player on sessions (player_id);
create index sessions_expiry on sessions (expires_at);

-- Every finished run, so new kinds of boards and profile statistics need no new data.
create table scores (
    run_id      uuid primary key,
    player_id   uuid not null references players on delete cascade,
    game        text not null,
    score       bigint not null,
    achieved_at timestamptz not null default now()
);
create index scores_best on scores (game, player_id, score desc, achieved_at);
create index scores_recent on scores (game, achieved_at);
create index scores_player on scores (player_id, achieved_at);
