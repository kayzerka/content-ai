"""Read-only course configuration and enrollment overview for CRM."""
def overview(db):
    def exists(name):
        return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(name,)).fetchone()
    def rows(sql):
        cur=db.execute(sql)
        keys=[d[0] for d in cur.description]
        return [dict(zip(keys,row)) for row in cur.fetchall()]
    return {
        'courses': rows("""SELECT c.course_key,c.product_id,c.individual_enabled,c.cohort_enabled,
            p.name,p.active,p.price_minor,p.currency FROM crm_course_catalog_v1 c
            JOIN crm_products p ON p.id=c.product_id ORDER BY p.name""") if exists('crm_course_catalog_v1') else [],
        'cohorts': rows("""SELECT id,course_key,starts_at,active,channel_id,group_id FROM crm_course_cohorts_v1
            ORDER BY starts_at DESC""") if exists('crm_course_cohorts_v1') else [],
        'gifts': rows("SELECT course_key,message_text FROM crm_course_materials_v1 WHERE step='WELCOME_GIFT'") if exists('crm_course_materials_v1') else [],
        'enrollments': rows("""SELECT order_id,contact_id,course_key,mode,cohort_id,status,created_at
            FROM crm_course_enrollments_v1 ORDER BY created_at DESC LIMIT 200""") if exists('crm_course_enrollments_v1') else [],
        'routes': rows("SELECT course_key,segment,product_id,campaign_id FROM crm_course_postcourse_routes_v1") if exists('crm_course_postcourse_routes_v1') else [],
        'campaigns': rows("SELECT id,product_id,channel FROM crm_marketing_campaign_drafts_v3 WHERE channel IN ('telegram','all')") if exists('crm_marketing_campaign_drafts_v3') else [],
        'selections': rows("SELECT order_id,segment,product_id FROM crm_course_postcourse_selection_v1") if exists('crm_course_postcourse_selection_v1') else [],
        'postcourse': rows("""SELECT order_id,segment,status FROM crm_course_postcourse_v1
            ORDER BY created_at DESC LIMIT 200""") if exists('crm_course_postcourse_v1') else [],
    }
