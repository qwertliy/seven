from fastapi import APIRouter

from app.api.admin.ai_phone import router as ai_phone_router
from app.api.admin.ai_phone_customer_config import router as ai_phone_customer_config_router
from app.api.admin.ai_phone_customer_fields import router as ai_phone_customer_fields_router
from app.api.admin.ai_phone_customer_leads import router as ai_phone_customer_leads_router
from app.api.admin.ai_phone_messages import router as ai_phone_messages_router
from app.api.admin.ai_assistant_config import router as ai_assistant_config_router
from app.api.admin.ai_grading_rules import router as ai_grading_rules_router
from app.api.admin.badge_counts import router as badge_counts_router
from app.api.admin.booking import router as booking_router
from app.api.admin.approvals import router as approvals_router
from app.api.admin.certificates import router as certificates_router
from app.api.admin.chrome_plugin import router as chrome_plugin_router
from app.api.admin.companies import router as companies_router
from app.api.admin.course_products import router as course_products_router
from app.api.admin.crm import router as crm_router
from app.api.admin.departments import router as departments_router
from app.api.admin.education_courses import router as education_courses_router
from app.api.admin.education_lifecycle import router as education_lifecycle_router
from app.api.admin.finance import router as finance_router
from app.api.admin.mock_exams import router as mock_exams_router
from app.api.admin.notifications import router as notifications_router
from app.api.admin.operation import router as operation_router
from app.api.admin.operation_logs import router as operation_logs_router
from app.api.admin.permissions import router as permissions_router
from app.api.admin.posts import router as posts_router
from app.api.admin.product_skus import router as product_skus_router
from app.api.admin.question_banks import router as question_banks_router
from app.api.admin.new_question_bank import router as new_question_bank_router
from app.api.admin.true_exams import router as true_exams_router
from app.api.admin.reminders import router as reminders_router
from app.api.admin.scheduled_jobs import router as scheduled_jobs_router
from app.api.admin.roles import router as roles_router
from app.api.admin.storage import router as storage_router
from app.api.admin.student_learning_records import router as student_learning_records_router
from app.api.admin.student_todos import router as student_todos_router
from app.api.admin.students import router as students_router
from app.api.admin.system import router as system_router
from app.api.admin.users import router as users_router
from app.api.admin.work_dimensions import router as work_dimensions_router

router = APIRouter(prefix="/api/admin", tags=["Admin"])

router.include_router(ai_phone_router)
router.include_router(ai_phone_customer_config_router)
router.include_router(ai_phone_customer_fields_router)
router.include_router(ai_phone_customer_leads_router)
router.include_router(ai_phone_messages_router)
router.include_router(ai_assistant_config_router)
router.include_router(ai_grading_rules_router)
router.include_router(badge_counts_router)
router.include_router(booking_router)
router.include_router(users_router)
router.include_router(roles_router)
router.include_router(storage_router)
router.include_router(reminders_router)
router.include_router(scheduled_jobs_router)
router.include_router(notifications_router)
router.include_router(operation_router)
router.include_router(operation_logs_router)
router.include_router(permissions_router)
router.include_router(approvals_router)
router.include_router(chrome_plugin_router)
router.include_router(companies_router)
router.include_router(crm_router)
router.include_router(departments_router)
router.include_router(posts_router)
router.include_router(work_dimensions_router)
router.include_router(certificates_router)
router.include_router(product_skus_router)
router.include_router(course_products_router)
router.include_router(education_courses_router)
router.include_router(question_banks_router)
router.include_router(new_question_bank_router)
router.include_router(true_exams_router)
router.include_router(students_router)
router.include_router(student_learning_records_router)
router.include_router(student_todos_router)
router.include_router(system_router)
router.include_router(education_lifecycle_router)
router.include_router(finance_router)
router.include_router(mock_exams_router)
