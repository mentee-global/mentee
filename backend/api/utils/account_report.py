from mongoengine.queryset.visitor import Q

from api.models import Admin, DirectMessage, PartnerProfile


def admin_firebase_uids():
    return [admin.firebase_uid for admin in Admin.objects.only("firebase_uid")]


def account_report_fields(accounts, assignment_field):
    ids = [account.id for account in accounts]
    fields = {
        str(profile_id): {
            "total_sent_messages": 0,
            "total_received_messages": 0,
            "partner": "",
        }
        for profile_id in ids
    }
    if not ids:
        return fields

    messages = (
        DirectMessage.objects.filter(Q(sender_id__in=ids) | Q(recipient_id__in=ids))
        .only("sender_id", "recipient_id")
        .no_cache()
    )
    for message in messages:
        sender = fields.get(str(message.sender_id))
        recipient = fields.get(str(message.recipient_id))
        if sender is not None:
            sender["total_sent_messages"] += 1
        if recipient is not None:
            recipient["total_received_messages"] += 1

    for partner in PartnerProfile.objects.only("organization", assignment_field):
        for assignment in getattr(partner, assignment_field) or []:
            row = fields.get(str(assignment.get("id")))
            if row is not None:
                row["partner"] = partner.organization or ""

    return fields
