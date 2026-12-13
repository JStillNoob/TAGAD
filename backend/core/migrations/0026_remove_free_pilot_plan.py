from decimal import Decimal
from django.db import migrations


def remove_free_pilot_plan(apps, schema_editor):
    SubscriptionPlan = apps.get_model('core', 'SubscriptionPlan')
    OrganizationSubscription = apps.get_model('core', 'OrganizationSubscription')
    PaymentRecord = apps.get_model('core', 'PaymentRecord')

    starter, _ = SubscriptionPlan.objects.get_or_create(
        code='starter',
        defaults={
            'name': 'Starter',
            'description': 'Monthly plan for a single college department or small school.',
            'billing_interval': 'monthly',
            'duration_days': 30,
            'price_php': Decimal('2499.00'),
            'max_classrooms': 3,
            'max_cameras': 9,
            'max_teachers': 15,
            'is_active': True,
            'is_public': True,
            'sort_order': 1,
        },
    )

    pilot = SubscriptionPlan.objects.filter(code='pilot').first()
    if pilot is not None:
        OrganizationSubscription.objects.filter(plan=pilot).update(plan=starter)
        PaymentRecord.objects.filter(plan=pilot).update(plan=starter)
        pilot.delete()

    for code, order in (('starter', 1), ('standard', 2), ('campus', 3)):
        SubscriptionPlan.objects.filter(code=code).update(sort_order=order)


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0025_alter_user_role'),
    ]

    operations = [
        migrations.RunPython(remove_free_pilot_plan, migrations.RunPython.noop),
    ]
