select cron.schedule(
    'kuqr-close-expired-sessions',
    '*/5 * * * *',
    $cron$
    select net.http_get(
        url := 'https://qr-attendance-system-azure.vercel.app/api/v1/cron/close-expired-sessions/',
        headers := jsonb_build_object(
            'Authorization',
            'Bearer ' || (
                select decrypted_secret
                from vault.decrypted_secrets
                where name = 'vercel_cron_secret'
            )
        ),
        timeout_milliseconds := 300000
    );
    $cron$
);

select cron.schedule(
    'kuqr-send-low-attendance-warnings',
    '0 15 * * *',
    $cron$
    select net.http_get(
        url := 'https://qr-attendance-system-azure.vercel.app/api/v1/cron/send-low-attendance-warnings/',
        headers := jsonb_build_object(
            'Authorization',
            'Bearer ' || (
                select decrypted_secret
                from vault.decrypted_secrets
                where name = 'vercel_cron_secret'
            )
        ),
        timeout_milliseconds := 300000
    );
    $cron$
);

select cron.schedule(
    'kuqr-purge-expired-exports',
    '0 * * * *',
    $cron$
    select net.http_get(
        url := 'https://qr-attendance-system-azure.vercel.app/api/v1/cron/purge-expired-exports/',
        headers := jsonb_build_object(
            'Authorization',
            'Bearer ' || (
                select decrypted_secret
                from vault.decrypted_secrets
                where name = 'vercel_cron_secret'
            )
        ),
        timeout_milliseconds := 300000
    );
    $cron$
);

select cron.schedule(
    'kuqr-purge-old-records',
    '0 2 * * 0',
    $cron$
    select net.http_get(
        url := 'https://qr-attendance-system-azure.vercel.app/api/v1/cron/purge-old-records/',
        headers := jsonb_build_object(
            'Authorization',
            'Bearer ' || (
                select decrypted_secret
                from vault.decrypted_secrets
                where name = 'vercel_cron_secret'
            )
        ),
        timeout_milliseconds := 300000
    );
    $cron$
);
