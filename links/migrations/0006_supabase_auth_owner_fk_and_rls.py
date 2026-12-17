from django.db import migrations
import sqlparse


FORWARD_SQL = """
DO $$
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM pg_constraint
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
"""


def apply_postgres_policies(apps, schema_editor):
    if schema_editor.connection.vendor == "postgresql":
        for statement in sqlparse.split(FORWARD_SQL):
            schema_editor.execute(statement)


class Migration(migrations.Migration):
    dependencies = [("links", "0005_link_owner_id_uuid")]

    operations = [migrations.RunPython(apply_postgres_policies, migrations.RunPython.noop)]
