from django.db import migrations, models


def copy_canonical_url_to_translations(apps, schema_editor):
    MetaTag = apps.get_model('seo', 'MetaTag')
    MetaTagTranslation = apps.get_model('seo', 'MetaTagTranslation')

    for meta_tag in MetaTag.objects.all().iterator():
        MetaTagTranslation.objects.filter(meta_tag=meta_tag).update(canonical_url=meta_tag.canonical_url)


class Migration(migrations.Migration):

    dependencies = [
        ('seo', '0002_metatag_translations'),
    ]

    operations = [
        migrations.AddField(
            model_name='metatagtranslation',
            name='canonical_url',
            field=models.URLField(blank=True, verbose_name='canonical url'),
        ),
        migrations.RunPython(copy_canonical_url_to_translations, migrations.RunPython.noop),
        migrations.RemoveField(
            model_name='metatag',
            name='canonical_url',
        ),
    ]
