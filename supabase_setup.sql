-- Run this in the Supabase SQL Editor AFTER `python manage.py migrate`.
-- Django creates the application tables; ownerless links are available to
-- guests, while account-owned links remain linked to Supabase Auth.

ALTER TABLE public.links ALTER COLUMN owner_id DROP NOT NULL;

DO $$
BEGIN
  IF NOT EXISTS (
    SELECT 1
    FROM pg_constraint
    WHERE conname = 'links_owner_id_auth_user_fk'
      AND conrelid = 'public.links'::regclass
  ) THEN
    ALTER TABLE public.links
      ADD CONSTRAINT links_owner_id_auth_user_fk
      FOREIGN KEY (owner_id) REFERENCES auth.users(id) ON DELETE CASCADE;
  END IF;
END
$$;

CREATE INDEX IF NOT EXISTS links_owner_created_idx
  ON public.links (owner_id, created_at DESC);

ALTER TABLE public.links ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.clicks ENABLE ROW LEVEL SECURITY;

DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE schemaname = 'public' AND tablename = 'links' AND policyname = 'Users can manage their own links') THEN
    CREATE POLICY "Users can manage their own links"
      ON public.links FOR ALL TO authenticated
      USING (auth.uid() = owner_id)
      WITH CHECK (auth.uid() = owner_id);
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE schemaname = 'public' AND tablename = 'clicks' AND policyname = 'Users can view clicks on their links') THEN
    CREATE POLICY "Users can view clicks on their links"
      ON public.clicks FOR SELECT TO authenticated
      USING (EXISTS (
        SELECT 1 FROM public.links
        WHERE links.id = clicks.link_id AND links.owner_id = auth.uid()
      ));
  END IF;
END
$$;
