from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('databases', '0001_initial'),
    ]

    operations = [
        migrations.AddField(
            model_name='databaseaccount',
            name='provisioned_at',
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AlterField(
            model_name='databaseaccount',
            name='is_provisioned',
            field=models.BooleanField(default=False, help_text='True after real MariaDB provisioning completed successfully.'),
        ),
    ]
