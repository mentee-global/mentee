from ast import Not
from flask import Blueprint, abort, request, send_file
from sqlalchemy import true
from datetime import datetime
import math
import requests
from io import BytesIO
from uuid import uuid4
from api.utils.google_storage import (
    delete_image_from_storage,
    read_railway_file,
    upload_image_to_storage,
    compress_image,
)
from botocore.exceptions import ClientError
from api.views.auth import create_firebase_user
from api.utils.request_utils import PartnerForm
from mongoengine.queryset.visitor import Q

from api.models import (
    Admin,
    DirectMessage,
    MenteeApplication,
    MentorApplication,
    NewMentorApplication,
    MentorProfile,
    MenteeProfile,
    Moderator,
    Support,
    Users,
    Image,
    Video,
    PartnerProfile,
    Notifications,
    Guest,
    Hub,
    Countries,
)
from api.utils.constants import PROFILE_COMPLETED, TRANSLATIONS, ALERT_TO_ADMINS
from api.utils.hub_links import hub_url_from_profile, profile_completed_url
from api.utils.request_utils import send_email
from api.utils.delivery import email_delivery_enabled
from api.core import create_response, logger
from api.utils.request_utils import (
    MentorForm,
    MenteeForm,
    EducationForm,
    VideoForm,
    is_invalid_form,
    imgur_client,
    application_model,
    get_profile_model,
)
from api.utils.constants import NEW_APPLICATION_STATUS
from api.utils.profile_parse import new_profile, edit_profile
from api.utils.email_sync import update_email_across_models
from api.utils.constants import Account
from api.utils.require_auth import (
    all_users,
    mentee_only,
    verify_user,
    get_optional_claims,
    hub_access_error,
)
from firebase_admin import auth as firebase_admin_auth

main = Blueprint("main", __name__)  # initialize blueprint


@main.route("/storage/<path:filename>", methods=["GET"])
def serve_railway_file(filename):
    if not filename.startswith(("images/", "bug-reports/")):
        abort(404)
    try:
        content, content_type = read_railway_file(filename)
    except (ClientError, KeyError):
        abort(404)
    response = send_file(
        BytesIO(content),
        mimetype=content_type,
        as_attachment=filename.startswith("bug-reports/"),
        download_name=filename.rsplit("/", 1)[-1],
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


def _preferred_language_for_profile(profile):
    preferred_language = getattr(profile, "preferred_language", "en-US")
    return preferred_language if preferred_language in TRANSLATIONS else "en-US"


def _complete_application_for_profile(email, account_type):
    if account_type == Account.MENTOR:
        models = (NewMentorApplication, MentorApplication)
    elif account_type == Account.MENTEE:
        models = (MenteeApplication,)
    elif account_type == Account.PARTNER:
        models = (PartnerApplication,)
    else:
        return

    for model in models:
        application = model.objects(email__iexact=email).first()
        if application:
            application.application_state = NEW_APPLICATION_STATUS["COMPLETED"]
            application.save()
            return


def _sync_profile_user(email, account_type, firebase_user, profile):
    user = Users.objects(email__iexact=email, role=str(account_type)).first()
    if not user:
        user = Users(
            firebase_uid=firebase_user.uid,
            email=email,
            role=str(account_type),
            verified=bool(firebase_user.email_verified),
        )
    else:
        user.firebase_uid = firebase_user.uid
        user.verified = bool(firebase_user.email_verified)
    user.save()

    if "user_id" in getattr(profile, "_fields", {}):
        profile.user_id = user
    if getattr(profile, "firebase_uid", None) != firebase_user.uid:
        profile.firebase_uid = firebase_user.uid
    return user


def _send_profile_complete_email(email, profile):
    preferred_language = _preferred_language_for_profile(profile)
    return send_email(
        recipient=email,
        data={
            "link": profile_completed_url(hub_url_from_profile(profile)),
            preferred_language: True,
            "subject": TRANSLATIONS[preferred_language]["profile_complete"],
        },
        template_id=PROFILE_COMPLETED,
    )


def _verified_emails_for_user_role(user_role):
    return {
        (u.email or "").lower()
        for u in Users.objects(role=user_role, verified=True).only("email")
        if u.email
    }


def _stage_for_profile(email, verified_emails):
    normalized = (email or "").lower()
    if normalized and normalized in verified_emails:
        return ("active", "Active")
    return ("active_unverified", "Profile — email unverified")


# GET request for /accounts/<type>
@main.route("/accounts/<int:account_type>", methods=["GET"])
# @all_users
def get_accounts(account_type):
    accounts = None
    show_all = request.args.get("all", "false").lower() == "true"
    if account_type == Account.MENTOR:
        if "restricted" in request.args and request.args["restricted"] == "true":
            if show_all:
                mentors_data = MentorProfile.objects().exclude(
                    "availability",
                    "videos",
                    "firebase_uid",
                    "linkedin",
                    "website",
                    "education",
                    "biography",
                    "taking_appointments",
                    "text_notifications",
                    "email_notifications",
                )
            else:
                mentors_data = MentorProfile.objects.filter(
                    paused_flag__ne=True
                ).exclude(
                    "availability",
                    "videos",
                    "firebase_uid",
                    "linkedin",
                    "website",
                    "education",
                    "biography",
                    "taking_appointments",
                    "text_notifications",
                    "email_notifications",
                )
        else:
            mentors_data = MentorProfile.objects().exclude(
                "availability",
                "videos",
                "firebase_uid",
                "linkedin",
                "website",
                "education",
                "biography",
                "taking_appointments",
                "text_notifications",
                "email_notifications",
            )
        all_partners = PartnerProfile.objects()
        partners_by_assign_mentor = {}
        for partner_account in all_partners:
            if partner_account.assign_mentors:
                for mentor_item in partner_account.assign_mentors:
                    partners_by_assign_mentor[str(mentor_item["id"])] = partner_account
        for account in mentors_data:
            if str(account.id) in partners_by_assign_mentor:
                pair_partner = partners_by_assign_mentor[str(account.id)]
                if pair_partner is not None:
                    partner_data = {
                        "id": str(pair_partner.id),
                        "email": pair_partner.email,
                        "organization": pair_partner.organization,
                        "person_name": pair_partner.person_name,
                        "website": pair_partner.website,
                        "image": pair_partner.image,
                        "restricted": pair_partner.restricted,
                        "assign_mentors": pair_partner.assign_mentors,
                        "assign_mentees": pair_partner.assign_mentees,
                    }
                    account.pair_partner = partner_data
            if accounts is None:
                accounts = []
            accounts.append(account)
    elif account_type == Account.MENTEE:
        if show_all or "restricted" in request.args:
            mentees_data = MenteeProfile.objects().exclude("video", "phone_number")
        else:
            mentees_data = MenteeProfile.objects(is_private=False).exclude(
                "video", "phone_number"
            )
        all_partners = PartnerProfile.objects()
        partners_by_assign_mentee = {}
        for partner_account in all_partners:
            if partner_account.assign_mentees:
                for mentee_item in partner_account.assign_mentees:
                    if "id" in mentee_item:
                        partners_by_assign_mentee[
                            str(mentee_item["id"])
                        ] = partner_account
        for account in mentees_data:
            if str(account.id) in partners_by_assign_mentee:
                pair_partner = partners_by_assign_mentee[str(account.id)]
                partner_data = {
                    "id": str(pair_partner.id),
                    "email": pair_partner.email,
                    "organization": pair_partner.organization,
                    "person_name": pair_partner.person_name,
                    "website": pair_partner.website,
                    "image": pair_partner.image,
                    "restricted": pair_partner.restricted,
                    "assign_mentors": pair_partner.assign_mentors,
                    "assign_mentees": pair_partner.assign_mentees,
                }
                account.pair_partner = partner_data
            if accounts is None:
                accounts = []
            accounts.append(account)
    elif account_type == Account.PARTNER:
        # Listing partners filtered by a hub is hub-scoped data: only that hub
        # (or staff) may enumerate its partners. General (non-hub) partner
        # browsing is unaffected (no hub_user_id supplied).
        requested_hub = request.args.get("hub_user_id", "")
        if requested_hub:
            get_optional_claims()
            err = hub_access_error(requested_hub)
            if err:
                return err
        Hub_users = Hub.objects()
        Hub_users_object = {}
        for hub_user in Hub_users:
            Hub_users_object[str(hub_user.id)] = {
                "name": hub_user.name,
                "url": hub_user.url,
                "email": hub_user.email,
                "image": hub_user.image,
            }

        # Check if we should include Hub accounts in Partners view
        include_hubs = request.args.get("include_hubs", "false").lower() == "true"

        if "restricted" in request.args:
            if request.args["restricted"] == "true":
                if "hub_user_id" in request.args:
                    if request.args["hub_user_id"] != "":
                        accounts = PartnerProfile.objects.filter(
                            restricted=True, hub_id=request.args["hub_user_id"]
                        )
                    else:
                        # Filter by include_hubs parameter
                        if include_hubs:
                            accounts = PartnerProfile.objects(restricted=True)
                        else:
                            accounts = PartnerProfile.objects.filter(
                                restricted=True, hub_id=None
                            )
                else:
                    # Filter by include_hubs parameter
                    if include_hubs:
                        accounts = PartnerProfile.objects(restricted=True)
                    else:
                        accounts = PartnerProfile.objects.filter(
                            restricted=True, hub_id=None
                        )
            else:
                if "hub_user_id" in request.args:
                    if request.args["hub_user_id"] != "":
                        accounts = PartnerProfile.objects.filter(
                            restricted__ne=True, hub_id=request.args["hub_user_id"]
                        )
                    else:
                        # Filter by include_hubs parameter
                        if include_hubs:
                            accounts = PartnerProfile.objects.filter(
                                restricted__ne=True
                            )
                        else:
                            accounts = PartnerProfile.objects.filter(
                                restricted__ne=True, hub_id=None
                            )
                else:
                    # Filter by include_hubs parameter
                    if include_hubs:
                        accounts = PartnerProfile.objects.filter(restricted__ne=True)
                    else:
                        accounts = PartnerProfile.objects.filter(
                            restricted__ne=True, hub_id=None
                        )
        else:
            if "hub_user_id" in request.args:
                if request.args["hub_user_id"] != "":
                    accounts = PartnerProfile.objects(
                        hub_id=request.args["hub_user_id"]
                    )
                else:
                    # Filter by include_hubs parameter
                    if include_hubs:
                        accounts = PartnerProfile.objects()
                    else:
                        accounts = PartnerProfile.objects(hub_id=None)
            else:
                # Filter by include_hubs parameter
                if include_hubs:
                    accounts = PartnerProfile.objects()
                else:
                    accounts = PartnerProfile.objects(hub_id=None)
        temp = []
        for account in accounts:
            if account.hub_id is not None:
                account.hub_user = Hub_users_object[str(account.hub_id)]
            temp.append(account)
        accounts = temp
    elif account_type == Account.GUEST:
        accounts = Guest.objects()
    elif account_type == Account.SUPPORT:
        accounts = Support.objects()
    elif account_type == Account.MODERATOR:
        accounts = Moderator.objects()
    elif account_type == Account.HUB:
        # The hub list is fetched publicly (anonymous visitors) to build the
        # per-hub login/invite routes, so it must NOT leak hub credentials.
        # Only an authenticated admin (the admin Hub-management table) gets the
        # full documents; everyone else gets a sanitized projection with just
        # what the public app needs for routing.
        claims = get_optional_claims()
        try:
            is_admin = claims is not None and int(claims.get("role")) == Account.ADMIN
        except (TypeError, ValueError):
            is_admin = False
        if is_admin:
            accounts = Hub.objects()
        else:
            accounts = [
                {
                    "_id": {"$oid": str(hub.id)},
                    "url": hub.url,
                    "name": hub.name,
                    "image": {"url": hub.image.url} if hub.image else None,
                    "preferred_language": hub.preferred_language,
                }
                for hub in Hub.objects()
            ]
    elif account_type == Account.ADMIN:
        accounts = Admin.objects()
    else:
        msg = "Given parameter does not match the current exiting account_types of accounts"
        return create_response(status=422, message=msg)

    return create_response(data={"accounts": accounts})


def _build_partner_lookup(all_partners, field):
    """Build a lookup dict mapping assigned mentor/mentee ID -> partner."""
    lookup = {}
    for partner in all_partners:
        items = getattr(partner, field, None)
        if items:
            for item in items:
                item_id = item.get("id") if isinstance(item, dict) else None
                if item_id:
                    lookup[str(item_id)] = partner
    return lookup


def _partner_to_dict(partner):
    return {
        "id": str(partner.id),
        "email": partner.email,
        "organization": partner.organization,
        "person_name": partner.person_name,
        "website": partner.website,
        "image": partner.image,
        "restricted": partner.restricted,
        "assign_mentors": partner.assign_mentors,
        "assign_mentees": partner.assign_mentees,
    }


def _enrich_with_partners(accounts, lookup):
    """Attach pair_partner data to accounts using lookup."""
    for account in accounts:
        partner = lookup.get(str(account.id))
        if partner:
            account.pair_partner = _partner_to_dict(partner)


@main.route("/accounts/<int:account_type>/search", methods=["GET"])
def search_accounts(account_type):
    try:
        page = max(1, int(request.args.get("page", 1)))
        page_size = max(1, min(int(request.args.get("page_size", 24)), 100))
    except (ValueError, TypeError):
        page = 1
        page_size = 24
    show_all = request.args.get("all", "false").lower() == "true"
    search = request.args.get("search", "").strip()
    location = request.args.get("location", "").strip()

    if account_type == Account.MENTOR:
        query = Q()

        if search:
            query &= Q(name__icontains=search) | Q(email__icontains=search)
        if location:
            query &= Q(location__icontains=location)

        languages = request.args.get("languages", "")
        if languages:
            query &= Q(languages__in=languages.split(","))

        specializations = request.args.get("specializations", "")
        if specializations:
            query &= Q(specializations__in=specializations.split(","))

        show_paused = request.args.get("show_paused", "false").lower() == "true"
        if not show_all and not show_paused:
            query &= Q(paused_flag__ne=True)

        # Filter by partner assignment
        partner_ids = request.args.get("partner_ids", "")
        if partner_ids:
            pid_list = partner_ids.split(",")
            partners = PartnerProfile.objects(id__in=pid_list)
            mentor_ids = set()
            for p in partners:
                if p.assign_mentors:
                    for m in p.assign_mentors:
                        if "id" in m:
                            mentor_ids.add(m["id"])
            query &= Q(id__in=list(mentor_ids))

        # Restricted partner user: only see assigned mentors
        restricted_partner_id = request.args.get("restricted_partner_id", "")
        if restricted_partner_id:
            try:
                rp = PartnerProfile.objects.get(id=restricted_partner_id)
                allowed_ids = []
                if rp.assign_mentors:
                    for m in rp.assign_mentors:
                        if "id" in m:
                            allowed_ids.append(m["id"])
                query &= Q(id__in=allowed_ids)
            except PartnerProfile.DoesNotExist:
                pass

        # Exclude mentors assigned to restricted partners
        exclude_restricted = (
            request.args.get("exclude_restricted", "false").lower() == "true"
        )
        if exclude_restricted:
            restricted_partners = PartnerProfile.objects(restricted=True)
            excluded_ids = set()
            for rp in restricted_partners:
                if rp.assign_mentors:
                    for m in rp.assign_mentors:
                        if "id" in m:
                            excluded_ids.add(m["id"])
            if excluded_ids:
                query &= Q(id__nin=list(excluded_ids))

        queryset = MentorProfile.objects.filter(query).exclude(
            "availability",
            "videos",
            "firebase_uid",
            "linkedin",
            "website",
            "education",
            "biography",
            "taking_appointments",
            "text_notifications",
            "email_notifications",
        )
        total = queryset.count()
        offset = (page - 1) * page_size
        accounts = list(queryset.skip(offset).limit(page_size))

        all_partners = PartnerProfile.objects()
        lookup = _build_partner_lookup(all_partners, "assign_mentors")
        _enrich_with_partners(accounts, lookup)

    elif account_type == Account.MENTEE:
        query = Q()

        if search:
            query &= Q(name__icontains=search) | Q(email__icontains=search)
        if location:
            query &= Q(location__icontains=location)

        languages = request.args.get("languages", "")
        if languages:
            query &= Q(languages__in=languages.split(","))

        specializations = request.args.get("specializations", "")
        if specializations:
            query &= Q(specializations__in=specializations.split(","))

        gender = request.args.get("gender", "").strip()
        if gender:
            query &= Q(gender__iexact=gender)

        show_private = request.args.get("show_private", "false").lower() == "true"
        if not show_all and not show_private:
            query &= Q(is_private=False)

        partner_ids = request.args.get("partner_ids", "")
        if partner_ids:
            pid_list = partner_ids.split(",")
            partners = PartnerProfile.objects(id__in=pid_list)
            mentee_ids = set()
            for p in partners:
                if p.assign_mentees:
                    for m in p.assign_mentees:
                        if "id" in m:
                            mentee_ids.add(m["id"])
            query &= Q(id__in=list(mentee_ids))

        restricted_partner_id = request.args.get("restricted_partner_id", "")
        if restricted_partner_id:
            try:
                rp = PartnerProfile.objects.get(id=restricted_partner_id)
                allowed_ids = []
                if rp.assign_mentees:
                    for m in rp.assign_mentees:
                        if "id" in m:
                            allowed_ids.append(m["id"])
                query &= Q(id__in=allowed_ids)
            except PartnerProfile.DoesNotExist:
                pass

        exclude_restricted = (
            request.args.get("exclude_restricted", "false").lower() == "true"
        )
        if exclude_restricted:
            restricted_partners = PartnerProfile.objects(restricted=True)
            excluded_ids = set()
            for rp in restricted_partners:
                if rp.assign_mentees:
                    for m in rp.assign_mentees:
                        if "id" in m:
                            excluded_ids.add(m["id"])
            if excluded_ids:
                query &= Q(id__nin=list(excluded_ids))

        queryset = MenteeProfile.objects.filter(query).exclude("video", "phone_number")
        total = queryset.count()
        offset = (page - 1) * page_size
        accounts = list(queryset.skip(offset).limit(page_size))

        all_partners = PartnerProfile.objects()
        lookup = _build_partner_lookup(all_partners, "assign_mentees")
        _enrich_with_partners(accounts, lookup)

    elif account_type == Account.PARTNER:
        query = Q()

        if search:
            query &= Q(organization__icontains=search) | Q(email__icontains=search)

        search_name = request.args.get("search_name", "").strip()
        if search_name:
            query &= Q(person_name__icontains=search_name) | Q(
                email__icontains=search_name
            )

        topics = request.args.get("topics", "").strip()
        if topics:
            query &= Q(topics__icontains=topics)

        regions = request.args.get("regions", "")
        if regions:
            query &= Q(regions__in=regions.split(","))

        sdgs = request.args.get("sdgs", "")
        if sdgs:
            query &= Q(sdgs__in=sdgs.split(","))

        hub_id = request.args.get("hub_id", "").strip()
        if hub_id:
            query &= Q(hub_id=hub_id)
        else:
            include_hubs = request.args.get("include_hubs", "false").lower() == "true"
            if not include_hubs:
                query &= Q(hub_id=None)

        if "restricted" in request.args:
            if request.args["restricted"] == "true":
                query &= Q(restricted=True)
            else:
                query &= Q(restricted__ne=True)

        queryset = PartnerProfile.objects.filter(query)
        total = queryset.count()
        offset = (page - 1) * page_size
        accounts = list(queryset.skip(offset).limit(page_size))

        Hub_users = Hub.objects()
        Hub_users_object = {}
        for hub_user in Hub_users:
            Hub_users_object[str(hub_user.id)] = {
                "name": hub_user.name,
                "url": hub_user.url,
                "email": hub_user.email,
                "image": hub_user.image,
            }
        for account in accounts:
            if account.hub_id is not None:
                hub_data = Hub_users_object.get(str(account.hub_id))
                if hub_data:
                    account.hub_user = hub_data
    else:
        return create_response(
            status=422,
            message="Search not supported for this account type",
        )

    return create_response(
        data={
            "accounts": accounts,
            "total": total,
            "page": page,
            "page_size": page_size,
            "total_pages": math.ceil(total / page_size) if page_size > 0 else 0,
        }
    )


# GET request for specific account based on id
@main.route("/account/<string:id>", methods=["GET"])
# @all_users
def get_account(id):
    try:
        account_type = request.args["account_type"]
        if isinstance(account_type, str):
            account_type = int(account_type)
    except:
        msg = "Missing account_type param or account_type param is not an int"
        return create_response(status=422, message=msg)

    account = None
    try:
        if account_type == Account.MENTEE:
            account = MenteeProfile.objects.get(id=id)
        elif account_type == Account.MENTOR:
            account = MentorProfile.objects.get(id=id)
        elif account_type == Account.PARTNER:
            account = PartnerProfile.objects.get(id=id)
            if "hub_id" in account and account.hub_id is not None:
                hub_profile = Hub.objects.get(id=account.hub_id)
                hub_user = {
                    "id": str(hub_profile.id),
                    "email": hub_profile.email,
                    "name": hub_profile.name,
                    "image": hub_profile.image,
                    "url": hub_profile.url,
                    "invite_key": hub_profile.invite_key,
                }
                account.hub_user = hub_user
            if account.assign_mentees is not None and len(account.assign_mentees) > 0:
                mentee_ids = [
                    mentee["id"] for mentee in account.assign_mentees if "id" in mentee
                ]
                mentee_ids_set = {str(mid) for mid in mentee_ids}

                mentee_verified_emails = _verified_emails_for_user_role("2")
                mentees = list(MenteeProfile.objects.filter(id__in=mentee_ids))
                send_messages = list(
                    DirectMessage.objects.filter(
                        Q(sender_id__in=mentee_ids) | Q(recipient_id__in=mentee_ids)
                    )
                )

                # Build (mentee_id, mentor_id) → [messages] lookup in a single pass
                # to avoid the O(mentees × mentors × messages) nested loop.
                messages_by_mentee_mentor = {}
                mentor_ids_seen = set()
                mentees_who_sent = set()
                for msg in send_messages:
                    sid, rid = str(msg.sender_id), str(msg.recipient_id)
                    if sid in mentee_ids_set:
                        mentee_id, mentor_id = sid, rid
                        mentees_who_sent.add(sid)
                    else:
                        mentee_id, mentor_id = rid, sid
                    mentor_ids_seen.add(mentor_id)
                    key = (mentee_id, mentor_id)
                    if key not in messages_by_mentee_mentor:
                        messages_by_mentee_mentor[key] = []
                    messages_by_mentee_mentor[key].append(msg)

                received_mentor_data = list(
                    MentorProfile.objects.filter(id__in=list(mentor_ids_seen))
                )
                mentor_data_objects = {str(m.id): m for m in received_mentor_data}

                temp = []
                for mentee in mentees:
                    mentee_id = str(mentee.id)
                    message_receive_data = []
                    if mentee_id in mentees_who_sent:
                        for received_mentor in received_mentor_data:
                            mentor_id = str(received_mentor.id)
                            msgs = messages_by_mentee_mentor.get(
                                (mentee_id, mentor_id), []
                            )
                            message_receive_data.append(
                                {
                                    "id": received_mentor.id,
                                    "image": mentor_data_objects[mentor_id].image,
                                    "receiver_name": mentor_data_objects[
                                        mentor_id
                                    ].name,
                                    "message_data": [m.to_mongo() for m in msgs],
                                    "numberOfMessages": len(msgs),
                                }
                            )
                    stage_id, stage_label = _stage_for_profile(
                        mentee.email, mentee_verified_emails
                    )
                    temp.append(
                        {
                            "id": mentee.id,
                            "name": mentee.name,
                            "email": mentee.email,
                            "image": mentee.image,
                            "message_receive_data": message_receive_data,
                            "effective_stage": stage_id,
                            "effective_stage_label": stage_label,
                        }
                    )
                account.assign_mentees = temp

            if account.assign_mentors is not None and len(account.assign_mentors) > 0:
                mentor_ids = [
                    mentor["id"] for mentor in account.assign_mentors if "id" in mentor
                ]
                mentor_ids_set = {str(mid) for mid in mentor_ids}

                mentor_verified_emails = _verified_emails_for_user_role("1")
                mentors = list(MentorProfile.objects.filter(id__in=mentor_ids))
                received_messages = list(
                    DirectMessage.objects.filter(
                        Q(recipient_id__in=mentor_ids) | Q(sender_id__in=mentor_ids)
                    )
                )

                # Build (mentor_id, other_id) → [messages] lookup in a single pass
                # to avoid the O(mentors × mentees × messages) nested loop.
                messages_by_mentor_other = {}
                other_ids_seen = set()
                mentors_who_received = set()
                for msg in received_messages:
                    sid, rid = str(msg.sender_id), str(msg.recipient_id)
                    if rid in mentor_ids_set:
                        mentor_id, other_id = rid, sid
                        mentors_who_received.add(rid)
                    else:
                        mentor_id, other_id = sid, rid
                    other_ids_seen.add(other_id)
                    key = (mentor_id, other_id)
                    if key not in messages_by_mentor_other:
                        messages_by_mentor_other[key] = []
                    messages_by_mentor_other[key].append(msg)

                sent_mentee_data = list(
                    MenteeProfile.objects.filter(id__in=list(other_ids_seen))
                )
                mentee_data_objects = {str(m.id): m for m in sent_mentee_data}

                temp = []
                for mentor in mentors:
                    mentor_id = str(mentor.id)
                    message_receive_data = []
                    if mentor_id in mentors_who_received:
                        for sent_mentee in sent_mentee_data:
                            mentee_id = str(sent_mentee.id)
                            msgs = messages_by_mentor_other.get(
                                (mentor_id, mentee_id), []
                            )
                            message_receive_data.append(
                                {
                                    "id": sent_mentee.id,
                                    "image": mentee_data_objects[mentee_id].image,
                                    "receiver_name": mentee_data_objects[
                                        mentee_id
                                    ].name,
                                    "message_data": [m.to_mongo() for m in msgs],
                                    "numberOfMessages": len(msgs),
                                }
                            )
                    stage_id, stage_label = _stage_for_profile(
                        mentor.email, mentor_verified_emails
                    )
                    temp.append(
                        {
                            "id": mentor.id,
                            "name": mentor.name,
                            "email": mentor.email,
                            "image": mentor.image,
                            "message_receive_data": message_receive_data,
                            "effective_stage": stage_id,
                            "effective_stage_label": stage_label,
                        }
                    )
                account.assign_mentors = temp

            # Pipeline: merge in mid-funnel applicants (PENDING / APPROVED /
            # BuildProfile / REJECTED) who named this partner on their
            # application. Without this, /partner-data only shows people who
            # already finished profile-build; partners can't see their
            # in-progress pipeline.
            from api.views.apply import (
                _compute_effective_stage,
                _STAGE_LABELS,
                _days_since,
            )

            partner_id_str = str(account.id)

            existing_mentees = list(account.assign_mentees or [])
            existing_mentee_emails = {
                (m.get("email") or "").lower()
                for m in existing_mentees
                if isinstance(m, dict)
            }
            mentee_profile_emails = {
                (e or "").lower() for e in MenteeProfile.objects.distinct("email") if e
            }
            mentee_verified_pipeline = _verified_emails_for_user_role("2")
            mentee_applicants = []
            for app in MenteeApplication.objects(
                partner=partner_id_str,
                application_state__ne="COMPLETED",
            ):
                email_lower = (app.email or "").lower()
                if email_lower in existing_mentee_emails:
                    continue  # already listed as a completed profile
                stage_id = _compute_effective_stage(
                    app.application_state,
                    email_lower,
                    mentee_profile_emails,
                    mentee_verified_pipeline,
                )
                mentee_applicants.append(
                    {
                        "id": app.id,
                        "name": app.name,
                        "email": app.email,
                        "image": None,
                        "message_receive_data": [],
                        "effective_stage": stage_id,
                        "effective_stage_label": _STAGE_LABELS[stage_id],
                        "application_state": app.application_state,
                        "days_since_submit": _days_since(app.date_submitted),
                        "is_applicant": True,
                    }
                )
            account.assign_mentees = existing_mentees + mentee_applicants

            existing_mentors = list(account.assign_mentors or [])
            existing_mentor_emails = {
                (m.get("email") or "").lower()
                for m in existing_mentors
                if isinstance(m, dict)
            }
            mentor_profile_emails = {
                (e or "").lower() for e in MentorProfile.objects.distinct("email") if e
            }
            mentor_verified_pipeline = _verified_emails_for_user_role("1")
            mentor_applicants = []
            for app in NewMentorApplication.objects(
                partner=partner_id_str,
                application_state__ne="COMPLETED",
            ):
                email_lower = (app.email or "").lower()
                if email_lower in existing_mentor_emails:
                    continue
                stage_id = _compute_effective_stage(
                    app.application_state,
                    email_lower,
                    mentor_profile_emails,
                    mentor_verified_pipeline,
                )
                mentor_applicants.append(
                    {
                        "id": app.id,
                        "name": app.name,
                        "email": app.email,
                        "image": None,
                        "message_receive_data": [],
                        "effective_stage": stage_id,
                        "effective_stage_label": _STAGE_LABELS[stage_id],
                        "application_state": app.application_state,
                        "days_since_submit": _days_since(app.date_submitted),
                        "is_applicant": True,
                    }
                )
            account.assign_mentors = existing_mentors + mentor_applicants

        elif account_type == Account.GUEST:
            account = Guest.objects.get(id=id)
        elif account_type == Account.SUPPORT:
            account = Support.objects.get(id=id)
        elif account_type == Account.MODERATOR:
            account = Moderator.objects.get(id=id)
        elif account_type == Account.HUB:
            account = Hub.objects.get(id=id)
        else:
            msg = "Level param doesn't match existing account types"
            return create_response(status=422, message=msg)
    except:
        msg = ""
        if account_type == Account.MENTEE:
            msg = "No mentee with that id"
        elif account_type == Account.MENTOR:
            msg = "No mentor with that id"
        elif account_type == Account.HUB:
            try:
                account = PartnerProfile.objects.get(id=id)
                hub_user = None
                if "hub_id" in account and account.hub_id is not None:
                    hub_profile = Hub.objects.get(id=account.hub_id)
                    hub_user = {
                        "id": str(hub_profile.id),
                        "email": hub_profile.email,
                        "name": hub_profile.name,
                        "image": hub_profile.image,
                        "url": hub_profile.url,
                        "invite_key": hub_profile.invite_key,
                    }
                account.hub_user = hub_user
                return create_response(data={"account": account})
            except:
                return create_response(status=422, message=msg)
        logger.info(msg)
        return create_response(status=422, message=msg)
    pair_partner = None
    if account_type == Account.MENTEE:
        target = {"id": id, "name": account.name}
        pair_partner = PartnerProfile.objects(assign_mentees__in=[target]).first()
    if account_type == Account.MENTOR:
        target = {"id": id, "name": account.name}
        pair_partner = PartnerProfile.objects(assign_mentors__in=[target]).first()
    if pair_partner is not None:
        partner_data = {
            "id": str(pair_partner.id),
            "email": pair_partner.email,
            "organization": pair_partner.organization,
            "person_name": pair_partner.person_name,
            "website": pair_partner.website,
            "image": pair_partner.image,
            "restricted": pair_partner.restricted,
            "assign_mentors": pair_partner.assign_mentors,
            "assign_mentees": pair_partner.assign_mentees,
        }
        account.pair_partner = partner_data
    return create_response(data={"account": account})


# POST request for a new account profile
@main.route("/account", methods=["POST"])
# @all_users
def create_mentor_profile():
    data = request.json
    email = (data.get("email") or "").strip().lower()
    data["email"] = email
    password = data.get("password")
    try:
        account_type = int(data["account_type"])
    except:
        msg = "Missing account_type param or account_type param is not an int"
        logger.info(msg)
        return create_response(status=422, message=msg)
    data["firebase_uid"] = "temp"
    if account_type == Account.MENTOR:
        data["taking_appointments"] = True

    # A hub owner's email must not be reused to create a mentor/mentee/partner
    # profile — it would make a confusing duplicate on the same Firebase user.
    if Hub.objects(email=email).first():
        msg = f"{email} is registered as a hub account"
        logger.info(msg)
        return create_response(status=422, message=msg)

    # Check for duplicate email before proceeding
    if account_type == Account.MENTOR:
        existing_mentor = MentorProfile.objects(email=email).first()
        if existing_mentor:
            msg = f"Email {email} is already registered as a mentor"
            logger.info(msg)
            return create_response(status=422, message=msg)
    elif account_type == Account.MENTEE:
        existing_mentee = MenteeProfile.objects(email=email).first()
        if existing_mentee:
            msg = f"Email {email} is already registered as a mentee"
            logger.info(msg)
            return create_response(status=422, message=msg)
    elif account_type == Account.PARTNER:
        existing_partner = PartnerProfile.objects(email=email).first()
        if existing_partner:
            msg = f"Email {email} is already registered as a partner"
            logger.info(msg)
            return create_response(status=422, message=msg)

    # If this profile is being created through a hub invite, the client supplies
    # hub_id. Never trust it blindly — require the matching invite_key for that
    # hub, so only people who actually hold the invite link can join. Without
    # this, anyone could attach themselves to any hub by passing its id.
    hub_id = data.get("hub_id")
    if hub_id:
        try:
            hub = Hub.objects.get(id=hub_id)
        except Exception:
            msg = "Invalid hub invite"
            logger.info(msg)
            return create_response(status=422, message=msg)
        submitted_key = data.get("invite_key")
        if not submitted_key or submitted_key != hub.invite_key:
            msg = "Invalid or missing hub invite key"
            logger.info(msg)
            return create_response(status=403, message=msg)

    validate_data = None
    if account_type == Account.MENTOR:
        validate_data = MentorForm.from_json(data)
    elif account_type == Account.MENTEE:
        validate_data = MenteeForm.from_json(data)
    elif account_type == Account.PARTNER:
        validate_data = PartnerForm.from_json(data)
    else:
        msg = "Level param does not match existing account types"
        logger.info(msg)
        return create_response(status=422, message=msg)

    msg, is_invalid = is_invalid_form(validate_data)
    if is_invalid:
        logger.info(msg)
        return create_response(status=422, message=msg)

    if "videos" in data and account_type == Account.MENTOR:
        for video in data["videos"]:
            validate_video = VideoForm.from_json(video)

            msg, is_invalid = is_invalid_form(validate_video)
            if is_invalid:
                logger.info(msg)
                return create_response(status=422, message=msg)

    elif data.get("video", False) and account_type == Account.MENTEE:
        validate_video = VideoForm.from_json(data["video"])

        msg, is_invalid = is_invalid_form(validate_video)
        if is_invalid:
            logger.info(msg)
            return create_response(status=422, message=msg)
        video_data = data.get("video")
        data["video"] = Video(
            title=video_data.get("title"),
            url=video_data.get("url"),
            tag=video_data.get("tag"),
            date_uploaded=video_data.get("date_uploaded"),
        )
    if data.get("video", False) and account_type == Account.MENTOR:
        validate_video = VideoForm.from_json(data["video"])

        msg, is_invalid = is_invalid_form(validate_video)
        if is_invalid:
            logger.info(msg)
            return create_response(status=422, message=msg)
        video_data = data.get("video")
        data["video"] = Video(
            title=video_data.get("title"),
            url=video_data.get("url"),
            tag=video_data.get("tag"),
            date_uploaded=video_data.get("date_uploaded"),
        )
    if "education" in data:
        for education in data["education"]:
            validate_education = EducationForm.from_json(education)

            msg, is_invalid = is_invalid_form(validate_education)
            if is_invalid:
                return create_response(status=422, message=msg)

    logger.info(
        {k: v for k, v in data.items() if k not in ("password", "confirmPassword")}
    )
    new_account = new_profile(data=data, profile_type=account_type)
    if not new_account:
        msg = "Could not parse Account Data"
        logger.info(msg)
        return create_response(status=400, message=msg)
    firebase_user, error_http_response = create_firebase_user(email, password)
    if error_http_response:
        # If create_firebase_user failed, the user likely doesn't exist in
        # Firebase yet. Only fall back to a lookup if it really does — otherwise
        # the lookup itself raises UserNotFoundError and Flask's global handler
        # surfaces "No user record found for the provided email…" to the UI,
        # masking the real cause (e.g. password too short).
        try:
            firebase_user = firebase_admin_auth.get_user_by_email(email)
        except Exception:
            return error_http_response
        if not firebase_user:
            return error_http_response

    firebase_uid = firebase_user.uid
    data["firebase_uid"] = firebase_uid
    new_account.firebase_uid = firebase_uid

    new_account.save()
    if account_type == Account.MENTOR:
        mentor_partenr_id = data.get("organization")
        if mentor_partenr_id is not None and mentor_partenr_id != 0:
            partenr_account = PartnerProfile.objects.get(id=mentor_partenr_id)
            if partenr_account is not None:
                assign_mentors = []
                if partenr_account.assign_mentors:
                    assign_mentors = partenr_account.assign_mentors
                assign_mentors.append(
                    {"id": str(new_account.id), "name": new_account.name}
                )
                partenr_account.assign_mentors = assign_mentors
                partenr_account.save()
    if account_type == Account.MENTEE:
        mentee_partenr_id = data.get("organization")
        if mentee_partenr_id is not None and mentee_partenr_id != 0:
            partenr_account = PartnerProfile.objects.get(id=mentee_partenr_id)
            if partenr_account is not None:
                assign_mentees = []
                if partenr_account.assign_mentees:
                    assign_mentees = partenr_account.assign_mentees
                assign_mentees.append(
                    {"id": str(new_account.id), "name": new_account.name}
                )
                partenr_account.assign_mentees = assign_mentees
                partenr_account.save()

    _sync_profile_user(email, account_type, firebase_user, new_account)
    new_account.save()
    _complete_application_for_profile(email, account_type)

    success, msg = _send_profile_complete_email(email, new_account)
    admin_data = Admin.objects()
    for admin in admin_data:
        txt_role = "Mentor"
        txt_name = ""
        if account_type == Account.MENTEE:
            txt_role = "Mentee"
        if account_type == Account.PARTNER:
            txt_role = "Partner"
            if "organization" in data:
                txt_name = data["organization"]
            else:
                txt_name = data["title"]
        else:
            txt_name = data["name"]
        success, msg = send_email(
            recipient=admin.email,
            template_id=ALERT_TO_ADMINS,
            data={
                "name": txt_name,
                "email": email,
                "role": txt_role,
                "action": "completed profile",
                new_account.preferred_language: True,
            },
        )

    notify = Notifications(
        message=(
            "New Mentor with name(" + new_account.name + ") has created profile"
            if account_type != Account.PARTNER
            else "New Partner with name("
            + new_account.person_name
            + ") has created profile"
        ),
        mentorId=str(new_account.id),
        readed=False,
        date_submitted=datetime.now(),
    )
    notify.save()
    if not success:
        logger.info(msg)
    return create_response(
        message=f"Successfully created {account_type} Profile account {new_account.email}",
        data={
            "mentorId": str(new_account.id),
            "email": new_account.email,
            "token": firebase_admin_auth.create_custom_token(
                firebase_uid, {"role": account_type}
            ).decode("utf-8"),
        },
    )


@main.route("/accountProfile", methods=["POST"])
# @all_users
def create_profile_existing_account():
    data = request.json
    email = (data.get("email") or "").strip().lower()
    data["email"] = email
    user = firebase_admin_auth.get_user_by_email(email)
    data["firebase_uid"] = user.uid
    try:
        account_type = int(data["account_type"])
    except:
        msg = "Missing account_type param or account_type param is not an int"
        logger.info(msg)
        return create_response(status=422, message=msg)

    # A hub owner's email must not be reused to create a mentor/mentee/partner
    # profile — it would make a confusing duplicate on the same Firebase user.
    if Hub.objects(email=email).first():
        msg = f"{email} is registered as a hub account"
        logger.info(msg)
        return create_response(status=422, message=msg)

    # Check for duplicate email before proceeding
    if account_type == Account.MENTOR:
        existing_mentor = MentorProfile.objects(email=email).first()
        if existing_mentor:
            msg = f"Email {email} is already registered as a mentor"
            logger.info(msg)
            return create_response(status=422, message=msg)
    elif account_type == Account.MENTEE:
        existing_mentee = MenteeProfile.objects(email=email).first()
        if existing_mentee:
            msg = f"Email {email} is already registered as a mentee"
            logger.info(msg)
            return create_response(status=422, message=msg)
    elif account_type == Account.PARTNER:
        existing_partner = PartnerProfile.objects(email=email).first()
        if existing_partner:
            msg = f"Email {email} is already registered as a partner"
            logger.info(msg)
            return create_response(status=422, message=msg)

    # If this profile is being created through a hub invite, the client supplies
    # hub_id. Never trust it blindly — require the matching invite_key for that
    # hub, so only people who actually hold the invite link can join. Without
    # this, anyone could attach themselves to any hub by passing its id.
    hub_id = data.get("hub_id")
    if hub_id:
        try:
            hub = Hub.objects.get(id=hub_id)
        except Exception:
            msg = "Invalid hub invite"
            logger.info(msg)
            return create_response(status=422, message=msg)
        submitted_key = data.get("invite_key")
        if not submitted_key or submitted_key != hub.invite_key:
            msg = "Invalid or missing hub invite key"
            logger.info(msg)
            return create_response(status=403, message=msg)

    validate_data = None
    if account_type == Account.MENTOR:
        validate_data = MentorForm.from_json(data)
    elif account_type == Account.MENTEE:
        validate_data = MenteeForm.from_json(data)
    elif account_type == Account.PARTNER:
        validate_data = PartnerForm.from_json(data)
    else:
        msg = "Level param does not match existing account types"
        logger.info(msg)
        return create_response(status=422, message=msg)

    msg, is_invalid = is_invalid_form(validate_data)
    if is_invalid:
        logger.info(msg)
        return create_response(status=422, message=msg)

    if data.get("videos", False) and account_type == Account.MENTOR:
        for video in data["videos"]:
            validate_video = VideoForm.from_json(video)

            msg, is_invalid = is_invalid_form(validate_video)
            if is_invalid:
                logger.info(msg)
                return create_response(status=422, message=msg)
    elif data.get("videos", False) and account_type == Account.MENTEE:
        validate_video = VideoForm.from_json(data["video"])

        msg, is_invalid = is_invalid_form(validate_video)
        if is_invalid:
            logger.info(msg)
            return create_response(status=422, message=msg)
        video_data = data.get("video")
        data["video"] = Video(
            title=video_data.get("title"),
            url=video_data.get("url"),
            tag=video_data.get("tag"),
            date_uploaded=video_data.get("date_uploaded"),
        )

    if "video" in data and account_type == Account.MENTOR:
        validate_video = VideoForm.from_json(data["video"])

        msg, is_invalid = is_invalid_form(validate_video)
        if is_invalid:
            logger.info(msg)
            return create_response(status=422, message=msg)
        video_data = data.get("video")
        data["video"] = Video(
            title=video_data.get("title"),
            url=video_data.get("url"),
            tag=video_data.get("tag"),
            date_uploaded=video_data.get("date_uploaded"),
        )
    if "education" in data:
        for education in data["education"]:
            validate_education = EducationForm.from_json(education)

            msg, is_invalid = is_invalid_form(validate_education)
            if is_invalid:
                return create_response(status=422, message=msg)

    logger.info(
        {k: v for k, v in data.items() if k not in ("password", "confirmPassword")}
    )
    new_account = new_profile(data=data, profile_type=account_type)

    if not new_account:
        msg = "Could not parse Account Data"
        logger.info(msg)
        return create_response(status=400, message=msg)

    _sync_profile_user(email, account_type, user, new_account)
    new_account.save()
    _complete_application_for_profile(email, account_type)

    success, msg = _send_profile_complete_email(email, new_account)
    if not success:
        logger.info(msg)

    admin_data = Admin.objects()
    for admin in admin_data:
        txt_role = "Mentor"
        txt_name = ""
        if account_type == Account.MENTEE:
            txt_role = "Mentee"
        if account_type == Account.PARTNER:
            txt_role = "Partner"
            if "organization" in data:
                txt_name = data["organization"]
            else:
                txt_name = data["title"]
        else:
            txt_name = data["name"]
        success, msg = send_email(
            recipient=admin.email,
            template_id=ALERT_TO_ADMINS,
            data={
                "name": txt_name,
                "email": email,
                "role": txt_role,
                "action": "completed profile",
                new_account.preferred_language: True,
            },
        )
    return create_response(
        message=f"Successfully created {account_type} Profile for existing account {new_account.email}",
        data={
            "mentorId": str(new_account.id),
            "email": new_account.email,
            "token": firebase_admin_auth.create_custom_token(
                new_account.firebase_uid, {"role": account_type}
            ).decode("utf-8"),
        },
    )


# PUT requests for /account
@main.route("/account/<id>", methods=["PUT"])
# @all_users
def edit_mentor(id):
    data = request.get_json()
    try:
        account_type = int(request.args["account_type"])
    except:
        msg = "Level param doesn't exist or isn't an int"
        return create_response(status=422, message=msg)

    # Try to retrieve account profile from database
    account = None
    try:
        token = request.headers.get("Authorization")
        claims = firebase_admin_auth.verify_id_token(token)
        login_user_role = claims.get("role")

        authorized, response = verify_user(account_type)
        if (
            not authorized
            and int(login_user_role) != Account.ADMIN
            and int(login_user_role) != Account.SUPPORT
            and int(login_user_role) != Account.HUB
        ):
            return response

        if account_type == Account.MENTEE:
            account = MenteeProfile.objects.get(id=id)
        elif account_type == Account.MENTOR:
            account = MentorProfile.objects.get(id=id)
        elif account_type == Account.PARTNER:
            account = PartnerProfile.objects.get(id=id)
        elif account_type == Account.HUB:
            try:
                account = Hub.objects.get(id=id)
            except:
                account = PartnerProfile.objects.get(id=id)
        elif account_type == Account.ADMIN:
            account = Admin.objects.get(id=id)
        else:
            msg = "Level param doesn't match existing account types"
            return create_response(status=422, message=msg)
    except:
        msg = ""
        if account_type == Account.MENTEE:
            msg = "No mentee with that id"
        elif account_type == Account.MENTOR:
            msg = "No mentor with that id"
        logger.info(msg)
        return create_response(status=422, message=msg)

    old_email = account.email.strip().lower() if account.email else account.email

    if not edit_profile(data, account):
        msg = "Couldn't update profile"
        return create_response(status=500, message=msg)
    new_email = account.email.strip().lower() if account.email else account.email
    if new_email and old_email and new_email != old_email:
        try:
            if account.firebase_uid:
                firebase_admin_auth.update_user(account.firebase_uid, email=new_email)
            else:
                firebase_user = firebase_admin_auth.get_user_by_email(old_email)
                firebase_admin_auth.update_user(firebase_user.uid, email=new_email)
        except Exception as exc:
            logger.error(
                f"Failed to update Firebase email {old_email} -> {new_email}: {exc}"
            )
            return create_response(status=422, message="Email update failed")

        update_email_across_models(old_email, new_email)
        account.email = new_email

    account.save()

    return create_response(status=200, message=f"Success")


@main.route("/account/<id>/image", methods=["PUT"])
# @all_users
def uploadImage(id):
    image = request.files["image"]
    try:
        account_type = request.form["account_type"]
        if isinstance(account_type, str):
            account_type = int(account_type)
    except:
        msg = "Level param doesn't exist or isn't an int"
        return create_response(status=422, message=msg)

    account = None

    try:
        token = request.headers.get("Authorization")
        if token is None:
            if account_type == Account.PARTNER:
                account = PartnerProfile.objects.get(id=id)
            elif account_type == Account.MENTEE:
                account = MenteeProfile.objects.get(id=id)
            elif account_type == Account.MENTOR:
                account = MentorProfile.objects.get(id=id)
            else:
                msg = "Level param doesn't match existing account types"
                return create_response(status=422, message=msg)
        else:
            claims = firebase_admin_auth.verify_id_token(token)
            login_user_role = claims.get("role")

            authorized, response = verify_user(account_type)
            if (
                not authorized
                and int(login_user_role) != Account.ADMIN
                and int(login_user_role) != Account.SUPPORT
                and int(login_user_role) != Account.HUB
            ):
                return response
            if account_type == Account.MENTEE:
                account = MenteeProfile.objects.get(id=id)
            elif account_type == Account.MENTOR:
                account = MentorProfile.objects.get(id=id)
            elif account_type == Account.PARTNER:
                account = PartnerProfile.objects.get(id=id)
            elif account_type == Account.HUB:
                account = Hub.objects.get(id=id)
            elif account_type == Account.ADMIN:
                account = Admin.objects.get(id=id)

            else:
                msg = "Level param doesn't match existing account types"
                return create_response(status=422, message=msg)
    except:
        msg = ""
        if account_type == Account.MENTEE:
            msg = "No mentee with that id"
        elif account_type == Account.MENTOR:
            msg = "No mentor with that id"
        logger.info(msg)
        return create_response(status=422, message=msg)

    new_file_name = f"{uuid4()}.jpg"
    try:
        public_url = upload_image_to_storage(compress_image(image), new_file_name)
    except:
        return create_response(status=500, message=f"Image upload failed")

    try:
        if account.image is True and account.image.url is not None:
            delete_image_from_storage(account.image.file_name)
    except:
        delete_image_from_storage(new_file_name)
        return create_response(
            status=500, message=f"Old image deletion failed, deleting new image"
        )

    new_image = Image(
        url=public_url,
        file_name=new_file_name,
    )
    account.image = new_image
    account.save()
    return create_response(status=200, message=f"Success")


# GET request for /account/<id>/private
@main.route("/account/<id>/private", methods=["GET"])
@mentee_only
def is_mentee_account_private(id):
    try:
        mentee = MenteeProfile.objects.get(id=id)
    except:
        msg = "No mentee with that id"
        logger.info(msg)
        return create_response(status=422, message=msg)

    return create_response(data={"private": True if mentee.is_private else False})


@main.route("/countries", methods=["GET"])
# @all_users
def getAllCountries():
    try:
        countries = Countries.objects()
    except:
        msg = "failed connection"
        logger.info(msg)
        return create_response(status=422, message=msg)

    return create_response(data={"countries": countries})


@main.route("/bug-report", methods=["POST"])
def submit_bug_report():
    """Endpoint to receive bug reports and send email notifications with attachments"""
    import os
    import base64
    from datetime import datetime
    from sendgrid import SendGridAPIClient
    from sendgrid.helpers.mail import (
        Mail,
        Attachment,
        FileContent,
        FileName,
        FileType,
        Disposition,
    )
    from api.utils.request_utils import sendgrid_key, sender_email
    from api.utils.google_storage import upload_bug_report_attachment
    from api.models import BugReport, Users

    # Get JSON data with size limit check
    try:
        data = request.get_json()
    except Exception as e:
        logger.error(f"Failed to parse request JSON: {e}")
        return create_response(status=400, message="Invalid request data")

    # Extract data from request
    description = data.get("description", "")
    user_name = data.get("user_name", "Not provided")
    user_email = data.get("user_email", "Not provided")
    role = data.get("role", "unknown")
    context = data.get("context", "app")
    page_url = data.get("page_url", "Not provided")
    file_attachments = data.get("attachments", [])

    # Limit number of attachments
    if len(file_attachments) > 3:
        return create_response(
            status=400, message="Too many attachments. Maximum 3 files allowed."
        )

    # Validate required fields
    if not description:
        return create_response(status=400, message="Description is required")

    # Try to find user_id if user is logged in (by email)
    user_id = None
    try:
        if user_email and user_email != "Not provided":
            user_obj = Users.objects(email=user_email).first()
            if user_obj:
                user_id = user_obj.id
    except Exception as e:
        logger.warning(f"Could not find user by email {user_email}: {e}")

    # Upload attachments to the configured object store
    uploaded_attachments = []
    for file_data in file_attachments:
        try:
            file_name = file_data.get("name", "attachment")
            file_content_base64 = file_data.get("content", "")
            file_type = file_data.get("type", "application/octet-stream")

            if file_content_base64:
                public_url, gcs_filename = upload_bug_report_attachment(
                    file_content_base64, file_name, file_type
                )

                uploaded_attachments.append(
                    {
                        "original_name": file_name,
                        "gcs_filename": gcs_filename,
                        "url": public_url,
                        "content_type": file_type,
                    }
                )
                logger.info(f"Uploaded attachment to storage: {file_name}")
        except Exception as e:
            logger.error(
                f"Failed to upload attachment {file_data.get('name', 'unknown')}: {e}"
            )
            # Continue with other attachments

    # Create BugReport document
    try:
        bug_report = BugReport(
            description=description,
            user_name=user_name,
            user_email=user_email,
            user_id=user_id,
            role=role,
            context=context,
            page_url=page_url,
            attachments=uploaded_attachments,
            date_submitted=datetime.utcnow(),
            status="new",
            email_sent=False,
        )
        bug_report.save()
        logger.info(f"Bug report saved to database: {bug_report.id}")
    except Exception as e:
        logger.error(f"Failed to save bug report to database: {e}")
        return create_response(status=500, message="Failed to save bug report")

    # Recipients list - currently just one, but structured for multiple in the future
    recipients = ["juan@menteeglobal.org", "letitia@menteeglobal.org"]

    # Build HTML email content with attachment links
    attachments_html = ""
    if uploaded_attachments:
        attachments_list = "<br>".join(
            [
                f"- <a href='{att['url']}'>{att['original_name']}</a>"
                for att in uploaded_attachments
            ]
        )
        attachments_html = f"""
        <p><strong>Attachments:</strong><br>{attachments_list}</p>
        """

    html_content = f"""
    <html>
        <body style="font-family: Arial, sans-serif; color: #333; line-height: 1.6;">
            <h2 style="color: #d32f2f;">Bug Report #{str(bug_report.id)}</h2>
            <hr style="border: 1px solid #ddd;" />
            
            <p><strong>Description:</strong></p>
            <p style="background-color: #f5f5f5; padding: 10px; border-left: 4px solid #d32f2f;">
                {description.replace(chr(10), '<br>')}
            </p>
            
            <h3 style="color: #666;">User Information</h3>
            <p><strong>Name:</strong> {user_name}</p>
            <p><strong>Email:</strong> {user_email}</p>
            <p><strong>Role:</strong> {role}</p>
            <p><strong>User ID:</strong> {user_id if user_id else 'Not logged in'}</p>
            
            <h3 style="color: #666;">Context</h3>
            <p><strong>Context:</strong> {context}</p>
            <p><strong>Page URL:</strong> <a href="{page_url}">{page_url}</a></p>
            <p><strong>Date Submitted:</strong> {bug_report.date_submitted.strftime('%Y-%m-%d %H:%M:%S')} UTC</p>
            
            {attachments_html}
            
            <hr style="border: 1px solid #ddd; margin-top: 20px;" />
            <p style="font-size: 12px; color: #999;">
                This bug report was submitted via the MENTEE platform.<br>
                Bug Report ID: {str(bug_report.id)}
            </p>
        </body>
    </html>
    """

    # Check if SendGrid is properly configured
    if not sendgrid_key or not email_delivery_enabled():
        logger.warning("Email delivery disabled or not configured")
        logger.info(
            f"Bug report #{bug_report.id} received from {user_name} ({user_email})"
        )
        logger.info(f"Would send to: {', '.join(recipients)}")
        if uploaded_attachments:
            logger.info(
                f"Attachments: {len(uploaded_attachments)} file(s) uploaded to GCS"
            )

        bug_report.email_sent = False
        bug_report.email_error = "Development mode - email not sent"
        bug_report.save()

        return create_response(
            status=200,
            message="Bug report submitted successfully (development mode)",
            data={"bug_report_id": str(bug_report.id)},
        )

    if not sender_email:
        logger.error("SENDER_EMAIL environment variable not set!")
        bug_report.email_sent = False
        bug_report.email_error = "SENDER_EMAIL not configured"
        bug_report.save()

        return create_response(
            status=500, message="Email configuration error: SENDER_EMAIL not set"
        )

    # Send emails with attachments
    success_count = 0
    failed_recipients = []
    email_error_msg = None

    for recipient in recipients:
        try:
            message = Mail(
                from_email=sender_email,
                to_emails=recipient,
                subject=f"Bug Report #{str(bug_report.id)} - MENTEE Platform",
                html_content=html_content,
            )

            # Add file attachments from the original data (for email convenience)
            for file_data in file_attachments:
                try:
                    file_name = file_data.get("name", "attachment")
                    file_content_base64 = file_data.get("content", "")
                    file_type = file_data.get("type", "application/octet-stream")

                    if file_content_base64:
                        attached_file = Attachment(
                            FileContent(file_content_base64),
                            FileName(file_name),
                            FileType(file_type),
                            Disposition("attachment"),
                        )
                        message.add_attachment(attached_file)
                except Exception as attach_error:
                    logger.warning(
                        f"Failed to attach file {file_data.get('name', 'unknown')} to email: {attach_error}"
                    )

            # Send email
            sg = SendGridAPIClient(sendgrid_key)
            response = sg.send(message)

            success_count += 1
            logger.info(
                f"Bug report #{bug_report.id} email sent successfully to {recipient}"
            )

        except Exception as e:
            failed_recipients.append(recipient)
            error_msg = str(e)
            email_error_msg = error_msg
            logger.error(f"Failed to send bug report email to {recipient}: {error_msg}")

    # Update bug report with email status
    if success_count > 0:
        bug_report.email_sent = True
        if failed_recipients:
            bug_report.email_error = f"Partial failure: {', '.join(failed_recipients)}"
    else:
        bug_report.email_sent = False
        bug_report.email_error = email_error_msg or "Unknown error"

    bug_report.save()

    # Return appropriate response
    if success_count == 0:
        return create_response(
            status=500,
            message=f"Bug report saved but failed to send emails: {', '.join(failed_recipients)}",
            data={"bug_report_id": str(bug_report.id)},
        )
    elif failed_recipients:
        return create_response(
            status=207,  # Multi-Status
            message=f"Bug report sent to {success_count} recipient(s), but failed for: {', '.join(failed_recipients)}",
            data={"bug_report_id": str(bug_report.id)},
        )

    return create_response(
        status=200,
        message="Bug report submitted successfully",
        data={"bug_report_id": str(bug_report.id)},
    )


# Public, rate-limited frontend error report endpoint.
# Errors are persisted to ErrorLog and may trigger a dev alert email.
_FE_ERROR_BUCKETS = {}  # ip -> (window_start_epoch, count)
_FE_ERROR_MAX_PER_MIN = 20


def _fe_rate_limited(ip: str) -> bool:
    import time

    now = int(time.time())
    window, count = _FE_ERROR_BUCKETS.get(ip, (now, 0))
    if now - window >= 60:
        _FE_ERROR_BUCKETS[ip] = (now, 1)
        return False
    if count >= _FE_ERROR_MAX_PER_MIN:
        return True
    _FE_ERROR_BUCKETS[ip] = (window, count + 1)
    return False


class _FrontendError(Exception):
    """Synthesized exception used to feed record_error from FE-reported errors."""

    pass


@main.route("/error/report", methods=["POST"])
def report_frontend_error():
    fwd = request.headers.get("X-Forwarded-For", "") or ""
    ip = (fwd.split(",")[0].strip() if fwd else request.remote_addr) or ""
    if _fe_rate_limited(ip):
        return create_response(status=429, message="Rate limited")

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return create_response(status=400, message="Invalid frontend report")
    message = str(data.get("message") or "Unknown frontend error")[:1024]
    stack = data.get("stack")
    stack = stack[:8192] if isinstance(stack, str) else ""
    exc = _FrontendError(message)

    extra = {
        "endpoint": data.get("endpoint") or data.get("url") or "frontend",
        "user_email": data.get("user_email"),
        "user_role": data.get("user_role"),
        "traceback": stack,
        "user_agent": data.get("user_agent"),
    }
    extra = {key: value for key, value in extra.items() if isinstance(value, str)}

    from api.utils.error_reporting import (
        frontend_error_severity,
        record_error,
        maybe_notify_dev,
    )

    severity = frontend_error_severity(message, stack)
    log_id = record_error(severity, "frontend", exc, request_obj=request, extra=extra)
    if log_id:
        maybe_notify_dev(log_id)
    return create_response(message="ok")
