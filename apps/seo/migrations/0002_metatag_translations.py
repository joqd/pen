import django.db.models.deletion
from django.db import migrations, models


def copy_metatags_to_translations(apps, schema_editor):
    MetaTag = apps.get_model('seo', 'MetaTag')
    MetaTagTranslation = apps.get_model('seo', 'MetaTagTranslation')

    for meta_tag in MetaTag.objects.all().iterator():
        MetaTagTranslation.objects.create(
            meta_tag=meta_tag,
            language='fa',
            title=meta_tag.title or '',
            description=meta_tag.description or '',
            og_title=meta_tag.og_title or meta_tag.title or '',
            og_description=meta_tag.og_description or meta_tag.description or '',
        )


class Migration(migrations.Migration):

    dependencies = [
        ('seo', '0001_initial'),
    ]

    operations = [
        migrations.CreateModel(
            name='MetaTagTranslation',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                (
                    'language',
                    models.CharField(
                        choices=[('fa', 'فارسی'), ('en', 'انگلیسی'), ('ru', 'روسی'), ('ar', 'عربی')],
                        max_length=10,
                        verbose_name='language',
                    ),
                ),
                ('title', models.CharField(blank=True, max_length=60, verbose_name='title')),
                ('description', models.CharField(blank=True, max_length=160, verbose_name='description')),
                ('og_title', models.CharField(blank=True, max_length=95, verbose_name='og title')),
                ('og_description', models.CharField(blank=True, max_length=200, verbose_name='og description')),
                (
                    'meta_tag',
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name='translations',
                        to='seo.metatag',
                        verbose_name='metatag',
                    ),
                ),
            ],
            options={
                'verbose_name': 'metatag translation',
                'verbose_name_plural': 'metatag translations',
                'ordering': ['language'],
                'constraints': [
                    models.UniqueConstraint(
                        fields=('meta_tag', 'language'), name='seo_metatagtranslation_unique_language'
                    ),
                    models.CheckConstraint(
                        condition=models.Q(('language__in', ['fa', 'en', 'ru', 'ar'])),
                        name='seo_metatagtranslation_valid_language',
                    ),
                ],
            },
        ),
        migrations.RunPython(copy_metatags_to_translations, migrations.RunPython.noop),
        migrations.RemoveField(
            model_name='metatag',
            name='description',
        ),
        migrations.RemoveField(
            model_name='metatag',
            name='og_description',
        ),
        migrations.RemoveField(
            model_name='metatag',
            name='og_title',
        ),
        migrations.RemoveField(
            model_name='metatag',
            name='title',
        ),
    ]
