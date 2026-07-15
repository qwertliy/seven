import sys
import argparse
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.reconciliation.runner import (
    print_c_crm_summary,
    print_c_crm_verify,
    print_source_summary,
    print_student_summary,
    print_channel_summary,
    print_sync_plan,
    print_legacy_exam_summary,
    print_legacy_cost_summary,
    print_legacy_teaching_summary,
    print_legacy_teaching_class_summary,
    print_legacy_course_learning_summary,
    print_legacy_course_learning_verify,
    print_course_sku_verify,
    run_question_bank_clear,
    run_question_bank_sql_export,
    run_question_bank_sync,
    run_auth_sync,
    run_c_crm_clear,
    run_c_crm_sync,
    run_c_crm_customer_sync,
    run_c_crm_fields_sync,
    run_c_crm_follow_sync,
    run_c_crm_lead_sync,
    run_certificate_dimension_sync,
    run_class_product_sync,
    run_channel_sync,
    run_legacy_exam_sync,
    run_legacy_cost_sync,
    run_legacy_order_correction_sql,
    run_legacy_teaching_sync,
    run_legacy_teaching_class_sync,
    run_legacy_course_learning_sync,
    run_course_sku_sync,
    run_order_student_link_sync,
    run_student_order_clear,
    run_student_sync,
    print_class_product_summary,
)


if __name__ == "__main__":
    command = sys.argv[1] if len(sys.argv) > 1 else "plan"
    if command == "plan":
        print_sync_plan()
    elif command == "summary":
        print_source_summary()
    elif command == "sync-auth":
        run_auth_sync()
    elif command == "sync-certificate-dimensions":
        parser = argparse.ArgumentParser()
        parser.add_argument("--output", type=str, default=None)
        args = parser.parse_args(sys.argv[2:])
        run_certificate_dimension_sync(output_path=args.output)
    elif command == "summary-class-products":
        print_class_product_summary()
    elif command == "sync-class-products":
        parser = argparse.ArgumentParser()
        parser.add_argument("--output", type=str, default=None)
        args = parser.parse_args(sys.argv[2:])
        run_class_product_sync(output_path=args.output)
    elif command == "summary-channels":
        print_channel_summary()
    elif command == "sync-channels":
        parser = argparse.ArgumentParser()
        parser.add_argument("--output", type=str, default=None)
        parser.add_argument("--force", action="store_true")
        args = parser.parse_args(sys.argv[2:])
        run_channel_sync(output_path=args.output, force=args.force)
    elif command == "summary-students":
        parser = argparse.ArgumentParser()
        parser.add_argument("--min-legacy-student-id", type=int, default=None)
        args = parser.parse_args(sys.argv[2:])
        print_student_summary(min_legacy_student_id=args.min_legacy_student_id)
    elif command == "sync-students":
        parser = argparse.ArgumentParser()
        parser.add_argument("--min-legacy-student-id", type=int, default=None)
        parser.add_argument("--output", type=str, default=None)
        parser.add_argument("--direct", action="store_true")
        args = parser.parse_args(sys.argv[2:])
        run_student_sync(
            min_legacy_student_id=args.min_legacy_student_id,
            output_path=args.output,
            direct=args.direct,
        )
    elif command == "clear-student-orders":
        parser = argparse.ArgumentParser()
        parser.add_argument("--confirm", action="store_true")
        parser.add_argument("--include-practice", action="store_true")
        parser.add_argument("--include-course-study", action="store_true")
        parser.add_argument("--min-legacy-student-id", type=int, default=None)
        parser.add_argument("--reset-sequence", action="store_true")
        args = parser.parse_args(sys.argv[2:])
        run_student_order_clear(
            confirm=args.confirm,
            include_practice=args.include_practice,
            include_course_study=args.include_course_study,
            min_legacy_student_id=args.min_legacy_student_id,
            reset_sequence=args.reset_sequence,
        )
    elif command == "correct-legacy-order-sql":
        parser = argparse.ArgumentParser()
        parser.add_argument("--order-no", required=True)
        parser.add_argument("--order-type", required=True)
        parser.add_argument("--operator-id", type=int, default=1)
        parser.add_argument("--reason", type=str, default=None)
        parser.add_argument("--deal-amount", type=str, default=None)
        parser.add_argument("--include-appraisal-fee", dest="include_appraisal_fee", action="store_true", default=True)
        parser.add_argument("--no-include-appraisal-fee", dest="include_appraisal_fee", action="store_false")
        parser.add_argument("--output", type=str, default=None)
        args = parser.parse_args(sys.argv[2:])
        run_legacy_order_correction_sql(
            order_no=args.order_no,
            order_type=args.order_type,
            operator_id=args.operator_id,
            reason=args.reason,
            deal_amount=args.deal_amount,
            include_appraisal_fee=args.include_appraisal_fee,
            output_path=args.output,
        )
    elif command == "summary-legacy-exams":
        print_legacy_exam_summary()
    elif command == "sync-legacy-exams":
        parser = argparse.ArgumentParser()
        parser.add_argument("--min-id", type=int, default=None)
        parser.add_argument("--min-legacy-exam-id", type=int, default=None)
        parser.add_argument("--output", type=str, default=None)
        parser.add_argument("--direct", action="store_true")
        args = parser.parse_args(sys.argv[2:])
        run_legacy_exam_sync(
            min_legacy_exam_id=args.min_legacy_exam_id or args.min_id,
            output_path=args.output,
            direct=args.direct,
        )
    elif command == "summary-legacy-costs":
        print_legacy_cost_summary()
    elif command == "summary-legacy-teaching":
        print_legacy_teaching_summary()
    elif command == "sync-legacy-teaching":
        parser = argparse.ArgumentParser()
        parser.add_argument("--min-id", type=int, default=None)
        parser.add_argument("--min-legacy-plan-id", type=int, default=None)
        parser.add_argument("--output", type=str, default=None)
        args = parser.parse_args(sys.argv[2:])
        run_legacy_teaching_sync(
            output_path=args.output,
            min_legacy_plan_id=args.min_legacy_plan_id or args.min_id,
        )
    elif command == "summary-legacy-teaching-classes":
        print_legacy_teaching_class_summary()
    elif command == "sync-legacy-teaching-classes":
        parser = argparse.ArgumentParser()
        parser.add_argument("--min-id", type=int, default=None)
        parser.add_argument("--min-legacy-class-id", type=int, default=None)
        parser.add_argument("--output", type=str, default=None)
        args = parser.parse_args(sys.argv[2:])
        run_legacy_teaching_class_sync(
            output_path=args.output,
            min_legacy_class_id=args.min_legacy_class_id or args.min_id,
        )
    elif command == "sync-legacy-costs":
        parser = argparse.ArgumentParser()
        parser.add_argument("--sample-limit", type=int, default=None)
        parser.add_argument("--min-id", type=int, default=None)
        parser.add_argument("--min-legacy-cost-id", type=int, default=None)
        parser.add_argument("--dry-run", action="store_true")
        args = parser.parse_args(sys.argv[2:])
        run_legacy_cost_sync(
            sample_limit=args.sample_limit,
            dry_run=args.dry_run,
            min_legacy_cost_id=args.min_legacy_cost_id or args.min_id,
        )
    elif command == "summary-legacy-courses":
        print_legacy_course_learning_summary()
    elif command == "sync-legacy-courses":
        parser = argparse.ArgumentParser()
        parser.add_argument("--sample-limit", type=int, default=None)
        parser.add_argument("--dry-run", action="store_true")
        parser.add_argument("--sync-resources-only", action="store_true")
        parser.add_argument("--sync-study-only", action="store_true")
        args = parser.parse_args(sys.argv[2:])
        run_legacy_course_learning_sync(
            dry_run=args.dry_run,
            sample_limit=args.sample_limit,
            sync_resources_only=args.sync_resources_only,
            sync_study_only=args.sync_study_only,
        )
    elif command == "verify-legacy-courses":
        print_legacy_course_learning_verify()
    elif command == "sync-course-skus":
        run_course_sku_sync()
    elif command == "verify-course-skus":
        print_course_sku_verify()
    elif command == "clear-question-bank":
        run_question_bank_clear()
    elif command == "sync-question-bank":
        parser = argparse.ArgumentParser()
        parser.add_argument("--sample-limit", type=int, default=None)
        parser.add_argument("--dry-run", action="store_true")
        args = parser.parse_args(sys.argv[2:])
        run_question_bank_sync(sample_limit=args.sample_limit, dry_run=args.dry_run)
    elif command == "export-question-bank-sql":
        parser = argparse.ArgumentParser()
        parser.add_argument("--output", type=str, default=None)
        parser.add_argument("--sample-limit", type=int, default=None)
        args = parser.parse_args(sys.argv[2:])
        run_question_bank_sql_export(output_path=args.output, sample_limit=args.sample_limit)
    elif command == "summary-c-crm":
        print_c_crm_summary()
    elif command == "clear-c-crm":
        run_c_crm_clear()
    elif command == "sync-c-crm":
        run_c_crm_sync()
    elif command == "sync-c-crm-fields":
        run_c_crm_fields_sync()
    elif command == "sync-c-crm-customers":
        run_c_crm_customer_sync()
    elif command == "sync-c-crm-leads":
        run_c_crm_lead_sync()
    elif command == "sync-c-crm-follow":
        run_c_crm_follow_sync()
    elif command == "sync-order-student-links":
        run_order_student_link_sync()
    elif command == "verify-c-crm":
        print_c_crm_verify()
    else:
        raise SystemExit(f"Unsupported command: {command}")
