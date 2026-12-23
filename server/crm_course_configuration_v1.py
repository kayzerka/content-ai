"""Configure course formats without changing payment or existing enrollments."""
from crm_course_delivery_v1 import delivery_transaction

def configure_formats(db, course_key, *, individual_enabled, cohort_enabled):
    if type(individual_enabled) is not bool or type(cohort_enabled) is not bool:
        raise ValueError('boolean formats required')
    with delivery_transaction(db):
        changed=db.execute("""UPDATE crm_course_catalog_v1
            SET individual_enabled=?,cohort_enabled=? WHERE course_key=?""",
            (int(individual_enabled),int(cohort_enabled),course_key)).rowcount
        if changed != 1:
            raise ValueError('unknown course')
    return dict(course_key=course_key,individual_enabled=individual_enabled,cohort_enabled=cohort_enabled)


def create_cohort(db, course_key, *, channel_id, group_id=None, starts_at, active=False):
    """Create an immutable destination contract; never reuse a cohort chat."""
    from datetime import datetime, timezone
    from uuid import uuid4
    import re
    from crm_course_delivery_v1 import init_delivery
    if type(active) is not bool:
        raise ValueError('boolean active required')
    for target in (channel_id, group_id):
        if target is not None and not re.fullmatch(r'-100[0-9]+', target):
            raise ValueError('numeric Telegram channel or supergroup ID required')
    if not channel_id or channel_id == group_id:
        raise ValueError('distinct channel and optional group required')
    start=datetime.fromisoformat(starts_at)
    if start.utcoffset() is None:
        raise ValueError('timezone required')
    start=start.astimezone(timezone.utc).isoformat()
    cohort_id=uuid4().hex
    with delivery_transaction(db):
        init_delivery(db)
        # Acquire a write lock before checking destination uniqueness.
        row=db.execute("""UPDATE crm_course_catalog_v1 SET cohort_enabled=cohort_enabled
            WHERE course_key=? AND cohort_enabled=1""",(course_key,))
        if row.rowcount != 1:
            raise ValueError('cohort format not enabled')
        for target in (channel_id, group_id):
            if target and db.execute("""SELECT 1 FROM crm_course_cohorts_v1
                WHERE channel_id=? OR group_id=?""",(target,target)).fetchone():
                raise ValueError('Telegram destination already assigned')
        db.execute("""INSERT INTO crm_course_cohorts_v1
            (id,course_key,channel_id,group_id,starts_at,active) VALUES(?,?,?,?,?,?)""",
            (cohort_id,course_key,channel_id,group_id,start,int(active)))
    return dict(id=cohort_id,course_key=course_key,channel_id=channel_id,
                group_id=group_id,starts_at=start,active=active)


def activate_cohort(db, course_key, cohort_id):
    from crm_course_delivery_v1 import init_delivery
    with delivery_transaction(db):
        init_delivery(db)
        changed=db.execute("""UPDATE crm_course_cohorts_v1 SET active=1
            WHERE id=? AND course_key=? AND EXISTS (
                SELECT 1 FROM crm_course_catalog_v1 c
                WHERE c.course_key=? AND c.cohort_enabled=1)""",
            (cohort_id,course_key,course_key)).rowcount
        if changed != 1:
            raise ValueError('unknown cohort or disabled cohort format')
    return dict(id=cohort_id,active=True)
