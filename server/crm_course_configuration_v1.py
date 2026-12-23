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
