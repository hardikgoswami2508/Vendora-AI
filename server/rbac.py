"""
Vendora AI - roles, permissions and route rules.

Every API request is checked against ROUTE_RULES on the server (the UI only hides what a role cannot use).
Vendor and Hiring Manager users are additionally limited to their own records (see scope helpers in index.py).
"""
import re

ROLES = {
    "admin": "Admin",
    "recruiter": "Recruiter",
    "hr": "HR Manager",
    "hiring_manager": "Hiring Manager",
    "vendor": "Vendor Partner",
    "management": "Management",
    "employee": "Employee",
}

ALL_PERMS = {
    "vendors.read", "vendors.write",
    "requirements.read", "requirements.write",
    "candidates.read", "candidates.create", "candidates.write", "cv.upload", "ai.read",
    "pipeline.move", "notes.write",
    "interviews.read", "interviews.write", "interviews.feedback", "scorecards.write",
    "offers.read", "offers.write", "offers.approve",
    "hr.read", "hr.write", "leave.apply", "leave.approve", "timesheets.write", "timesheets.approve",
    "analytics.read", "activity.read", "users.manage",
    # 1.6.0
    "audit.read", "privacy.manage", "settings.manage", "comms.send", "templates.manage",
    "requisitions.read", "requisitions.create", "requisitions.approve", "talent.read",
    "invoices.read", "invoices.write", "self.service",
    # 1.7.0 - Singapore MOM employment compliance
    "sg.read", "sg.write", "sg.rules.manage", "sg.devices.manage",
}

ROLE_PERMS = {
    "admin": set(ALL_PERMS),
    "recruiter": {
        "vendors.read", "vendors.write", "requirements.read", "requirements.write",
        "candidates.read", "candidates.create", "candidates.write", "cv.upload", "ai.read",
        "pipeline.move", "notes.write", "interviews.read", "interviews.write", "interviews.feedback",
        "scorecards.write", "offers.read", "offers.write", "analytics.read", "activity.read", "leave.apply",
        "comms.send", "templates.manage", "requisitions.read", "requisitions.create", "talent.read", "self.service",
    },
    "hr": {
        "vendors.read", "requirements.read", "candidates.read", "ai.read", "pipeline.move", "notes.write",
        "interviews.read", "offers.read", "offers.write", "offers.approve",
        "hr.read", "hr.write", "leave.apply", "leave.approve", "timesheets.write", "timesheets.approve",
        "analytics.read", "activity.read",
        "privacy.manage", "comms.send", "templates.manage", "requisitions.read", "requisitions.create",
        "requisitions.approve", "talent.read", "invoices.read", "invoices.write", "self.service",
        "sg.read", "sg.write", "sg.devices.manage",
    },
    "hiring_manager": {  # limited to requirements where they are the hiring manager
        "requirements.read", "candidates.read", "ai.read", "pipeline.move", "notes.write",
        "interviews.read", "interviews.feedback", "scorecards.write", "offers.read", "activity.read", "leave.apply",
        "requisitions.read", "requisitions.create", "self.service",
    },
    "vendor": {  # limited to their own company's requirements and candidates
        "vendors.read", "requirements.read", "candidates.read", "candidates.create", "cv.upload",
        "interviews.read", "activity.read",
    },
    "management": {  # read-only
        "vendors.read", "requirements.read", "candidates.read", "ai.read", "interviews.read", "offers.read",
        "hr.read", "analytics.read", "activity.read",
        "audit.read", "requisitions.read", "talent.read", "invoices.read", "self.service", "sg.read",
    },
    "employee": {  # staff and consultants: self-service only (own profile, leave, timesheets, documents)
        "leave.apply", "self.service",
    },
}

SCOPED_ROLES = {"vendor", "hiring_manager"}
SELF_ONLY_ROLES = {"employee"}

# (method, path regex, permission). First match wins. None = any signed-in user. "public" = no sign-in needed.
ROUTE_RULES = [
    ("GET", r"/api/public/.*", "public"),
    ("POST", r"/api/public/apply", "public"),
    ("POST", r"/api/public/privacy-request", "public"),
    ("POST", r"/api/public/offer/[A-Za-z0-9_-]+/(accept|decline)", "public"),
    ("POST", r"/api/auth/(forgot|reset)", "public"),
    ("POST", r"/api/public/sg/devices/events", "public"),  # device/kiosk webhook - authenticated by its own API key, not a session

    # Singapore MOM compliance - employee self-service (checked in the handler, same pattern as /api/my/*)
    ("GET", r"/api/my/sg/attendance", "self.service"),
    ("POST", r"/api/my/sg/attendance", "self.service"),
    ("GET", r"/api/my/sg/payslips(/\d+/html)?", "self.service"),
    ("GET", r"/api/my/sg/leave-entitlement", "self.service"),

    # Notifications, preferences and self-service (checked in the handlers)
    ("GET", r"/api/notifications", None),
    ("POST", r"/api/notifications/read", None),
    ("GET", r"/api/me/preferences", None),
    ("PATCH", r"/api/me/preferences", None),
    ("GET", r"/api/holidays", None),
    ("GET", r"/api/my/(dashboard|profile|timesheets)", "self.service"),
    ("PATCH", r"/api/my/profile", "self.service"),
    ("POST", r"/api/my/timesheets", "self.service"),
    ("POST", r"/api/my/tasks/\d+/(done|undo)", "self.service"),
    ("POST", r"/api/my/offboarding-tasks/\d+/(done|undo)", "self.service"),
    ("POST", r"/api/my/documents", "self.service"),
    ("GET", r"/api/documents/\d+/file", None),

    # Admin settings, outbox, audit, privacy
    ("GET", r"/api/settings", "settings.manage"),
    ("PATCH", r"/api/settings", "settings.manage"),
    ("POST", r"/api/settings/test-email", "settings.manage"),
    ("GET", r"/api/outbox", "settings.manage"),
    ("POST", r"/api/outbox/\d+/retry", "settings.manage"),
    ("GET", r"/api/audit", "audit.read"),
    ("GET", r"/api/privacy/(overview|requests)", "privacy.manage"),
    ("POST", r"/api/privacy/requests", "privacy.manage"),
    ("PATCH", r"/api/privacy/requests/\d+", "privacy.manage"),
    ("GET", r"/api/privacy/candidates/\d+/export", "privacy.manage"),
    ("POST", r"/api/privacy/candidates/\d+/anonymise", "privacy.manage"),
    ("POST", r"/api/privacy/retention/run", "privacy.manage"),

    # Email templates and candidate communication
    ("GET", r"/api/email-templates", "comms.send"),
    ("POST", r"/api/email-templates", "templates.manage"),
    ("PATCH", r"/api/email-templates/\d+", "templates.manage"),
    ("DELETE", r"/api/email-templates/\d+", "templates.manage"),
    ("POST", r"/api/email-templates/\d+/render", "comms.send"),
    ("GET", r"/api/candidates/\d+/communications", "candidates.read"),
    ("POST", r"/api/candidates/\d+/email", "comms.send"),

    # Requisitions, talent pool, reports
    ("GET", r"/api/requisitions(/\d+)?", "requisitions.read"),
    ("POST", r"/api/requisitions", "requisitions.create"),
    ("PATCH", r"/api/requisitions/\d+", "requisitions.create"),
    ("POST", r"/api/requisitions/\d+/(submit|cancel)", "requisitions.create"),
    ("POST", r"/api/requisitions/\d+/(approve|reject)", "requisitions.approve"),
    ("GET", r"/api/talent", "talent.read"),
    ("POST", r"/api/talent/\d+/reengage", "candidates.write"),
    ("GET", r"/api/reports/recruitment", "analytics.read"),

    # Offer letters and interview invites
    ("GET", r"/api/offers/\d+/letter", "offers.read"),
    ("POST", r"/api/offers/\d+/resend-link", "offers.write"),
    ("GET", r"/api/interviews/\d+/ics", "interviews.read"),
    ("POST", r"/api/interviews/check-clash", "interviews.read"),
    ("POST", r"/api/interviews/\d+/send-invite", "interviews.write"),

    # HR additions
    ("POST", r"/api/holidays", "hr.write"),
    ("PATCH", r"/api/holidays/\d+", "hr.write"),
    ("DELETE", r"/api/holidays/\d+", "hr.write"),
    ("GET", r"/api/employees/\d+/documents", "hr.read"),
    ("POST", r"/api/employees/\d+/documents", "hr.write"),
    ("PATCH", r"/api/documents/\d+", "hr.write"),
    ("DELETE", r"/api/documents/\d+", "hr.write"),
    ("POST", r"/api/employees/\d+/invite", "hr.write"),
    ("GET", r"/api/employees/\d+/leave-adjustments", "hr.read"),
    ("POST", r"/api/employees/\d+/leave-adjustments", "hr.write"),
    ("DELETE", r"/api/leave-adjustments/\d+", "hr.write"),
    ("POST", r"/api/employees/\d+/offboarding", "hr.write"),
    ("GET", r"/api/offboarding(/\d+)?", "hr.read"),
    ("PATCH", r"/api/offboarding/\d+", "hr.write"),
    ("POST", r"/api/offboarding/\d+/(complete|cancel)", "hr.write"),
    ("POST", r"/api/offboarding/\d+/tasks", "hr.write"),
    ("PATCH", r"/api/offboarding-tasks/\d+", "hr.write"),
    ("DELETE", r"/api/offboarding-tasks/\d+", "hr.write"),
    ("GET", r"/api/invoices(/\d+(/html)?)?", "invoices.read"),
    ("POST", r"/api/invoices/preview", "invoices.write"),
    ("POST", r"/api/invoices", "invoices.write"),
    ("PATCH", r"/api/invoices/\d+", "invoices.write"),
    ("POST", r"/api/invoices/\d+/(issue|paid|cancel|email)", "invoices.write"),
    ("DELETE", r"/api/invoices/\d+", "invoices.write"),
    ("GET", r"/api/clients", "invoices.read"),
    ("POST", r"/api/clients", "invoices.write"),
    ("PATCH", r"/api/clients/\d+", "invoices.write"),
    ("GET", r"/api/(me|stats|my-dashboard|search|meta)", None),
    ("PATCH", r"/api/me", None),
    ("POST", r"/api/auth/logout", None),

    ("GET", r"/api/vendors(/\d+(/stats)?)?", "vendors.read"),
    ("POST", r"/api/vendors", "vendors.write"),
    ("PATCH", r"/api/vendors/\d+", "vendors.write"),
    ("DELETE", r"/api/vendors/\d+", "vendors.write"),

    ("GET", r"/api/requirements(/\d+)?", "requirements.read"),
    ("POST", r"/api/requirements", "requirements.write"),
    ("PATCH", r"/api/requirements/\d+", "requirements.write"),
    ("DELETE", r"/api/requirements/\d+", "requirements.write"),

    ("GET", r"/api/candidates/\d+/(notes|timeline|scorecards)", "candidates.read"),
    ("POST", r"/api/candidates/\d+/notes", "notes.write"),
    ("POST", r"/api/candidates/\d+/stage", "pipeline.move"),
    ("POST", r"/api/candidates/upload-cv", "cv.upload"),
    ("POST", r"/api/candidates/\d+/rescore", "candidates.write"),
    ("GET", r"/api/candidates(/\d+(/cv(/preview)?)?)?", "candidates.read"),
    ("POST", r"/api/candidates", "candidates.create"),
    ("PATCH", r"/api/candidates/\d+", "candidates.write"),
    ("DELETE", r"/api/candidates/\d+", "candidates.write"),
    ("GET", r"/api/pipeline", "candidates.read"),

    ("GET", r"/api/interviews/\d+/scorecards", "interviews.read"),
    ("POST", r"/api/interviews/\d+/scorecards", "scorecards.write"),
    ("GET", r"/api/interviews(/\d+)?", "interviews.read"),
    ("POST", r"/api/interviews", "interviews.write"),
    ("PATCH", r"/api/interviews/\d+", "interviews.feedback"),  # field-level check in the handler
    ("DELETE", r"/api/interviews/\d+", "interviews.write"),

    ("PATCH", r"/api/bulk", "candidates.write"),
    ("GET", r"/api/activity", "activity.read"),
    ("GET", r"/api/analytics", "analytics.read"),

    ("GET", r"/api/offers(/\d+)?", "offers.read"),
    ("POST", r"/api/offers", "offers.write"),
    ("PATCH", r"/api/offers/\d+", "offers.write"),
    ("POST", r"/api/offers/\d+/(approve|reject)", "offers.approve"),
    ("POST", r"/api/offers/\d+/(submit|send|accept|decline|withdraw)", "offers.write"),

    ("GET", r"/api/employees(/\d+)?", "hr.read"),
    ("POST", r"/api/employees", "hr.write"),
    ("PATCH", r"/api/employees/\d+", "hr.write"),
    ("DELETE", r"/api/employees/\d+", "hr.write"),
    ("POST", r"/api/employees/\d+/onboarding", "hr.write"),
    ("PATCH", r"/api/onboarding/\d+", "hr.write"),
    ("DELETE", r"/api/onboarding/\d+", "hr.write"),
    ("GET", r"/api/onboarding", "hr.read"),

    ("GET", r"/api/leaves", None),                       # HR sees all; others see their own
    ("POST", r"/api/leaves", None),                      # own leave (leave.apply) or anyone's (hr.write)
    ("POST", r"/api/leaves/\d+/(approve|reject)", "leave.approve"),
    ("POST", r"/api/leaves/\d+/cancel", None),

    ("GET", r"/api/placements(/\d+)?", "hr.read"),
    ("POST", r"/api/placements", "hr.write"),
    ("PATCH", r"/api/placements/\d+", "hr.write"),
    ("DELETE", r"/api/placements/\d+", "hr.write"),

    ("GET", r"/api/timesheets", "hr.read"),
    ("POST", r"/api/timesheets", "timesheets.write"),
    ("POST", r"/api/timesheets/\d+/submit", "timesheets.write"),
    ("POST", r"/api/timesheets/\d+/(approve|reject)", "timesheets.approve"),

    ("GET", r"/api/users", "users.manage"),
    ("POST", r"/api/users", "users.manage"),
    ("PATCH", r"/api/users/\d+", "users.manage"),
    ("POST", r"/api/users/\d+/reset-password", "users.manage"),
    ("POST", r"/api/users/\d+/unlock", "users.manage"),

    # Singapore MOM compliance
    ("GET", r"/api/sg/dashboard", "sg.read"),
    ("GET", r"/api/sg/rules(/[\w.]+(/history)?)?", "sg.read"),
    ("POST", r"/api/sg/rules", "sg.rules.manage"),
    ("GET", r"/api/sg/employees/\d+/profile", "sg.read"),
    ("POST", r"/api/sg/employees/\d+/profile", "sg.write"),
    ("PATCH", r"/api/sg/employees/\d+/profile", "sg.write"),
    ("GET", r"/api/sg/employees/\d+/profile/reveal", "sg.write"),
    ("GET", r"/api/sg/employees/\d+/leave-entitlement", "sg.read"),
    ("GET", r"/api/sg/employees/\d+/records-export", "sg.read"),
    ("GET", r"/api/sg/employees/\d+/retention", "sg.read"),
    ("GET", r"/api/sg/employees/\d+/record-completeness", "sg.read"),
    ("GET", r"/api/sg/employees/\d+/attendance", "sg.read"),
    ("POST", r"/api/sg/employees/\d+/attendance", "sg.write"),
    ("GET", r"/api/sg/employees/\d+/overtime/monthly", "sg.read"),
    ("GET", r"/api/sg/employees/\d+/restday/alerts", "sg.read"),
    ("POST", r"/api/sg/attendance/\d+/(approve|reject|dispute|correct)", "sg.write"),
    ("GET", r"/api/sg/devices", "sg.read"),
    ("POST", r"/api/sg/devices", "sg.devices.manage"),
    ("PATCH", r"/api/sg/devices/\d+", "sg.devices.manage"),
    ("GET", r"/api/sg/device-logs", "sg.read"),
    ("GET", r"/api/sg/overtime", "sg.read"),
    ("POST", r"/api/sg/overtime", "sg.write"),
    ("POST", r"/api/sg/overtime/\d+/(approve|reject|exempt|mark-paid)", "sg.write"),
    ("GET", r"/api/sg/restday", "sg.read"),
    ("POST", r"/api/sg/restday", "sg.write"),
    ("POST", r"/api/sg/restday/\d+/(approve|reject)", "sg.write"),
    ("GET", r"/api/sg/holidays", "sg.read"),
    ("POST", r"/api/sg/holidays", "sg.write"),
    ("PATCH", r"/api/sg/holidays/\d+", "sg.write"),
    ("DELETE", r"/api/sg/holidays/\d+", "sg.write"),
    ("POST", r"/api/sg/holidays/[\w-]+/work", "sg.write"),
    ("GET", r"/api/sg/payslips(/\d+/html)?", "sg.read"),
    ("POST", r"/api/sg/payslips", "sg.write"),
    ("POST", r"/api/sg/payslips/\d+/send", "sg.write"),
]
_COMPILED = [(m, re.compile(r"^" + p + r"$"), perm) for m, p, perm in ROUTE_RULES]


def perms_for(role):
    return ROLE_PERMS.get(role, set())


def has(session, perm):
    return perm in perms_for((session or {}).get("role"))


def rule_for(method, path):
    """Return (matched, permission). Unknown API routes are denied for safety."""
    for m, rx, perm in _COMPILED:
        if m == method and rx.match(path):
            return True, perm
    return False, None
