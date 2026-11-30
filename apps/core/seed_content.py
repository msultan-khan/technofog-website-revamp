"""Starter content for seed_site. Kept separate from the command so it is easy to edit.

Nothing here claims client results. Testimonials, case studies, projects and team members are created as
drafts titled "[Sample]" so they never appear publicly until a real one replaces them.
"""

CONTENT_TYPES = [
    # slug, name/plural, singular, icon, flags, fields
    ("blogs", "Blogs", "Blog", "journal-text", dict(supports_comments=True, supports_cover_image=True, position=10),
     [("key_takeaways", "Key takeaways", "list", False, False)]),
    ("projects", "Projects", "Project", "kanban", dict(supports_author=False, position=20),
     [("client_name", "Client / business", "text", False, True), ("industry", "Industry", "text", False, True),
      ("technologies", "Technologies used", "list", False, False), ("duration", "Project duration", "text", False, False),
      ("challenges", "Business challenges", "rich_text", False, False), ("solutions", "Implemented solutions", "rich_text", False, False),
      ("results", "Results and outcomes (Label | Value)", "key_value", False, False)]),
    ("services", "Services", "Service", "briefcase", dict(supports_author=False, supports_tags=False, supports_publish_date=False, position=5),
     [("icon", "Icon (Bootstrap Icons name)", "text", False, False), ("benefits", "Benefits (Title | Text)", "key_value", False, False),
      ("features", "Features (Title | Text)", "key_value", False, False), ("process_steps", "Process steps (Title | Text)", "key_value", False, False),
      ("pricing", "Pricing information (optional)", "text", False, False)]),
    ("case-studies", "Case Studies", "Case Study", "clipboard-data", dict(supports_author=False, position=25),
     [("client_name", "Client / business", "text", False, True), ("industry", "Industry", "text", False, True),
      ("technologies", "Technologies used", "list", False, False), ("duration", "Project duration", "text", False, False),
      ("challenges", "Business challenges", "rich_text", False, False), ("solutions", "Implemented solutions", "rich_text", False, False),
      ("results", "Results and outcomes (Label | Value)", "key_value", False, False)]),
    ("resources", "Resources", "Resource", "folder2-open", dict(position=40),
     [("resource_type", "Resource type", "select", True, True), ("file", "Downloadable file", "file", False, False),
      ("external_url", "External link", "url", False, False)]),
    ("industries", "Industries", "Industry", "buildings", dict(supports_author=False, supports_tags=False, supports_publish_date=False,
                                                               supports_categories=False, position=15),
     [("icon", "Icon (Bootstrap Icons name)", "text", False, False), ("challenges", "Typical challenges", "list", False, False)]),
    ("testimonials", "Testimonials", "Testimonial", "chat-quote", dict(is_public=False, supports_body=False, supports_author=False,
                                                                       supports_categories=False, supports_tags=False, supports_seo=False,
                                                                       supports_related=False, position=60),
     [("quote", "Quote", "textarea", True, False), ("person_name", "Person", "text", True, False),
      ("person_title", "Job title", "text", False, False), ("company", "Company", "text", False, False)]),
    ("team-members", "Team Members", "Team Member", "people", dict(supports_author=False, supports_tags=False, supports_categories=False,
                                                                  supports_publish_date=False, position=50),
     [("linkedin_url", "LinkedIn profile", "url", False, False)]),
    ("faqs", "FAQs", "FAQ", "question-circle", dict(is_public=False, supports_author=False, supports_tags=False, supports_seo=False,
                                                    supports_featured_image=False, supports_publish_date=False, supports_subcategories=False,
                                                    supports_related=False, position=70), []),
    ("business-insights", "Business Insights", "Business Insight", "lightbulb", dict(supports_cover_image=True, position=30),
     [("key_takeaways", "Key takeaways", "list", False, False)]),
]

RESOURCE_TYPES = "Guide\nChecklist\nTemplate\nReport\nWebinar"

CATEGORIES = {
    "blogs": ["Zoho CRM", "Business Automation", "AI & Technology", "Business Management", "Digital Transformation"],
    "projects": ["CRM Implementations", "Business Automation", "Custom Software", "AI Solutions"],
    "services": ["Zoho Consulting", "Django Development", "AI Integration", "Business Mentorship"],
    "resources": ["Guides", "Checklists", "Templates"],
    "faqs": ["General", "Engagements", "Zoho"],
}

STD_PROCESS = [("Discovery", "We review goals, current processes and systems with your stakeholders."),
               ("Design", "We agree scope, success measures and the target solution in writing."),
               ("Delivery", "We build in short iterations with regular reviews."),
               ("Launch and support", "We train your team, go live and refine after launch.")]

SERVICES = [
    ("Zoho CRM Consultation and Implementation", "zoho-crm-consultation-and-implementation", "Zoho Consulting", "person-lines-fill",
     "Design and implement Zoho CRM around how your sales team actually sells, from lead capture to closed deal.",
     [("Pipeline visibility", "Accurate, real-time view of every deal and forecast."), ("Consistent sales process", "Stages, rules and automation that every rep follows."),
      ("Less admin", "Automated follow-ups and data entry free up selling time.")],
     [("Process mapping", "Lead, deal and account lifecycle designed with your team."), ("Configuration", "Modules, fields, layouts, Blueprints and roles."),
      ("Data migration", "Clean import from spreadsheets or a previous CRM."), ("Training", "Role-based training and documentation.")]),
    ("Zoho One Implementation and Business Automation", "zoho-one-implementation", "Zoho Consulting", "grid-3x3-gap",
     "Connect sales, finance, support and operations on Zoho One so data flows between departments without re-keying.",
     [("One source of truth", "Shared customer data across departments."), ("Lower software sprawl", "Fewer disconnected tools to pay for and maintain."),
      ("Scalable operations", "Processes that hold up as headcount grows.")],
     [("Application roadmap", "Which Zoho apps to deploy, and in what order."), ("Cross-app workflows", "CRM, Books, Desk, Projects and more working together."),
      ("Access and security", "Roles, profiles and data sharing rules."), ("Adoption plan", "Rollout by team with training.")]),
    ("Business Process Automation", "business-process-automation", None, "lightning-charge",
     "Remove repetitive manual work from approvals, notifications, document generation and reporting.",
     [("Time back", "Hours of manual work automated every week."), ("Fewer errors", "Rules run the same way every time."), ("Faster cycle times", "Approvals and hand-offs happen immediately.")],
     [("Process audit", "Identify the highest-value automation opportunities."), ("Workflow build", "Rules, triggers and scheduled jobs."),
      ("Document automation", "Quotes, contracts and invoices generated from data."), ("Monitoring", "Alerts when an automation fails.")]),
    ("Business Mentorship and Consulting", "business-mentorship-and-consulting", "Business Mentorship", "compass",
     "Practical guidance for founders and leadership teams on operations, systems and scaling decisions.",
     [("Clear priorities", "Focus on the few changes that move the business."), ("Experienced perspective", "An outside view on systems and process decisions."),
      ("Accountability", "Regular sessions that keep plans moving.")],
     [("Operational review", "Assessment of how the business runs today."), ("Growth planning", "Systems and process roadmap aligned with goals."),
      ("Regular sessions", "Structured mentoring cadence."), ("Decision support", "Help evaluating tools, hires and vendors.")]),
    ("CRM Customization and Integration", "crm-customization-and-integration", "Zoho Consulting", "plug",
     "Extend your CRM with custom modules, functions and integrations with the other systems your business depends on.",
     [("Fits your business", "The CRM adapts to your process, not the other way round."), ("Connected systems", "Data synchronised with accounting, ERP and marketing tools."),
      ("Reliable data", "Validation and automation keep records clean.")],
     [("Custom modules and fields", "Model the data your business needs."), ("Custom functions", "Deluge and API-based logic."),
      ("Integrations", "REST APIs, webhooks and middleware."), ("Testing", "Sandbox testing before production changes.")]),
    ("Custom Software Development", "custom-software-development", None, "code-slash",
     "Bespoke web applications and internal tools when off-the-shelf software does not fit.",
     [("Built for your process", "Software designed around your workflows."), ("You own it", "Source code and documentation handed over."),
      ("Maintainable", "Clean architecture and automated tests.")],
     [("Requirements and design", "User stories, data model and interface design."), ("Development", "Iterative builds with demos."),
      ("Quality assurance", "Automated and manual testing."), ("Deployment", "Hosting setup, monitoring and handover.")]),
    ("Python and Django Development", "python-and-django-development", "Django Development", "filetype-py",
     "Robust Python and Django applications, APIs and data tools built to production standards.",
     [("Proven stack", "Mature, secure and well-documented technology."), ("Fast delivery", "Django's batteries-included approach shortens build time."),
      ("Scalable", "Architected to grow with usage.")],
     [("Web applications", "Customer portals, dashboards and internal tools."), ("APIs", "REST APIs for mobile apps and integrations."),
      ("Data processing", "Imports, ETL jobs and reporting."), ("Upgrades", "Modernising legacy Django projects.")]),
    ("AI Integration and AI-Powered Business Solutions", "ai-integration-and-ai-powered-solutions", "AI Integration", "cpu",
     "Apply AI where it measurably helps: document processing, assistants, classification and insight generation.",
     [("Practical use cases", "AI applied to specific, measurable problems."), ("Your data, governed", "Clear rules on what data AI can access."),
      ("Integrated", "AI inside the tools your team already uses.")],
     [("Readiness assessment", "Identify use cases and data requirements."), ("Prototypes", "Quick proofs of value before full investment."),
      ("Integration", "AI connected to CRM, documents and workflows."), ("Guardrails", "Human review, logging and access controls.")]),
    ("Workflow Automation", "workflow-automation", None, "diagram-2",
     "Automate multi-step workflows across teams and applications, with clear ownership at every step.",
     [("Predictable delivery", "Every request follows the same path."), ("Visibility", "See where each item is and who owns it."), ("Scales with volume", "More work without more admin.")],
     [("Workflow design", "States, owners and service levels."), ("Automation", "Triggers, assignments and escalations."),
      ("Notifications", "Email and in-app alerts."), ("Reporting", "Throughput and bottleneck dashboards.")]),
    ("Digital Transformation Consulting", "digital-transformation-consulting", None, "arrow-repeat",
     "A practical roadmap for moving from spreadsheets and disconnected tools to integrated digital operations.",
     [("A realistic roadmap", "Sequenced initiatives with clear value."), ("Reduced risk", "Changes delivered in manageable phases."), ("Stakeholder alignment", "Leadership and teams agree on the plan.")],
     [("Current state assessment", "Systems, data and process review."), ("Target operating model", "How the business should run."),
      ("Roadmap", "Prioritised initiatives and budgets."), ("Change management", "Communication and training plans.")]),
    ("Business Process Optimization", "business-process-optimization", None, "speedometer2",
     "Find and remove the bottlenecks, duplicate steps and hand-off delays that slow your business down.",
     [("Shorter cycle times", "Work moves through the business faster."), ("Lower cost", "Less rework and fewer manual steps."), ("Clear ownership", "Every step has an accountable owner.")],
     [("Process mapping", "Document how work really flows today."), ("Analysis", "Identify waste, delays and risks."),
      ("Redesign", "Simplified future-state processes."), ("Implementation", "Systems and automation to support the change.")]),
    ("Technical Consulting", "technical-consulting", None, "tools",
     "Independent advice on architecture, integrations, vendor selection and technical risk.",
     [("Informed decisions", "Options compared on cost, risk and fit."), ("Reduced technical risk", "Problems found before they become expensive."),
      ("Vendor neutrality", "Recommendations based on your needs.")],
     [("Architecture review", "Assessment of current systems and integrations."), ("Vendor selection", "Requirements, shortlists and evaluations."),
      ("Technical due diligence", "Code and system reviews."), ("Advisory", "Ongoing technical guidance.")]),
]

INDUSTRIES = [
    ("Professional Services", "briefcase", "Consultancies, agencies and firms that sell expertise and need tight control of pipeline, projects and billing."),
    ("Manufacturing", "gear-wide-connected", "Manufacturers coordinating quotes, orders, inventory and after-sales service across teams."),
    ("Healthcare", "heart-pulse", "Care providers and health businesses managing intake, scheduling and regulated data."),
    ("Real Estate", "house-door", "Brokerages and property firms tracking leads, listings, deals and client relationships."),
    ("Distribution and Wholesale", "truck", "Distributors managing accounts, pricing, orders and fulfilment."),
    ("Education and Training", "mortarboard", "Training providers and institutions managing enquiries, enrolments and learners."),
]

FAQS = [
    ("General", "What does a typical engagement look like?",
     "<p>Most engagements start with a short discovery phase to understand goals, current processes and systems. We then agree scope, deliverables, assumptions and exclusions in writing before any build work begins.</p>"),
    ("General", "Do you work with small and mid-sized businesses?",
     "<p>Yes. Our work is designed for SMBs and mid-market organisations that have outgrown spreadsheets and disconnected tools.</p>"),
    ("Engagements", "How are projects priced?",
     "<p>Most projects are fixed scope with milestone-based payments, agreed after discovery. Ongoing support and smaller changes can be arranged separately.</p>"),
    ("Engagements", "How long does an implementation take?",
     "<p>It depends on scope, data migration and integrations. We confirm a realistic schedule in the proposal after discovery, with milestones you can track.</p>"),
    ("Engagements", "Will our team be trained?",
     "<p>Yes. Training and handover documentation are part of every implementation so your team can run the system confidently.</p>"),
    ("Zoho", "Can you migrate data from our current CRM or spreadsheets?",
     "<p>Yes. We plan, clean, map and test the migration, and agree what is migrated before go-live.</p>"),
]

BLOG_POSTS = [
    ("How to Automate Business Processes Without Losing Control", "how-to-automate-business-processes", "Business Automation",
     "A practical framework for choosing what to automate first, and how to keep ownership clear once you do.",
     """<p>Automation fails most often for a simple reason: teams automate a process nobody fully understands. Before building anything, map how the work actually flows today, including the exceptions people handle by memory.</p>
<h2>Start with volume and pain</h2><p>List the processes that are repetitive, rule-based and frequent. Score each on time spent per week, error impact and how often it blocks other work. The best first candidates are high-volume, low-judgement tasks such as lead routing, approval reminders and status updates.</p>
<h2>Define ownership before automation</h2><p>Every automated step still needs a human owner who is notified when something fails. Write down who owns each rule and how exceptions are escalated.</p>
<h2>Automate in small, reviewable steps</h2><p>Ship one automation, measure it for two weeks, then move to the next. Small releases make problems easy to trace and build trust with the team.</p>
<h3>A simple checklist</h3><ul><li>Is the process documented?</li><li>Are the rules stable?</li><li>Who is alerted when it fails?</li><li>How will you measure success?</li></ul>""",
     ["Map the real process before automating it", "Prioritise high-volume, rule-based tasks", "Give every automation a human owner"]),
    ("Five Signs Your Business Has Outgrown Spreadsheets", "signs-your-business-has-outgrown-spreadsheets", "Digital Transformation",
     "Spreadsheets are a great start. These warning signs show when they start costing more than they save.",
     """<p>Spreadsheets are flexible and familiar, which is exactly why they spread. The cost appears gradually: duplicated versions, broken formulas and decisions made on stale numbers.</p>
<h2>1. Nobody trusts the numbers</h2><p>If meetings start with a debate about which file is correct, the data has stopped being useful.</p>
<h2>2. Key knowledge lives with one person</h2><p>When a single team member is the only one who understands the workbook, the business carries a real continuity risk.</p>
<h2>3. Reporting takes days</h2><p>Manual consolidation each month is a sign that the data structure needs a proper system.</p>
<h2>4. Customers fall through the cracks</h2><p>Missed follow-ups usually trace back to tracking leads and tasks in separate files.</p>
<h2>5. Growth adds admin, not capacity</h2><p>If every new client means more copy-paste, the process will not scale.</p>""",
     ["Conflicting versions erode trust in data", "Single-person dependency is a business risk", "Manual reporting signals a structural problem"]),
    ("Designing a CRM Pipeline Your Sales Team Will Actually Use", "designing-a-crm-pipeline", "Zoho CRM",
     "Pipeline stages should describe what the buyer has done, not what the rep hopes will happen.",
     """<p>A CRM pipeline is only as good as the discipline behind it. The most common problem is stages that describe rep activity rather than buyer commitment.</p>
<h2>Define stages by exit criteria</h2><p>Each stage needs a clear, verifiable exit criterion, for example "decision maker confirmed" or "proposal accepted in principle".</p>
<h2>Keep required fields minimal</h2><p>Ask only for data that drives a decision or a report. Every extra mandatory field reduces adoption.</p>
<h2>Automate the follow-up</h2><p>Use workflow rules to create tasks when deals stall, so pipeline hygiene does not depend on memory.</p>""",
     ["Stages should reflect buyer commitments", "Fewer mandatory fields improve adoption", "Automate stalled-deal follow-ups"]),
    ("Where AI Actually Helps Small and Mid-Sized Businesses", "where-ai-helps-smbs", "AI & Technology",
     "Skip the hype: the most valuable AI use cases in SMBs are narrow, measurable and close to existing workflows.",
     """<p>The best AI projects in smaller businesses solve a specific problem inside a workflow people already use.</p>
<h2>Document processing</h2><p>Extracting data from invoices, forms and emails removes manual entry and speeds up processing.</p>
<h2>Drafting and summarising</h2><p>Assistants that draft replies or summarise long threads save time when a human reviews the output.</p>
<h2>Classification and routing</h2><p>Sorting incoming requests by type and urgency gets work to the right person faster.</p>
<h2>Start with governance</h2><p>Decide what data the AI may access, who reviews its output and how results are logged before you scale.</p>""",
     ["Narrow use cases deliver measurable value", "Keep a human in the loop", "Set data access rules first"]),
    ("Building an Operating Rhythm for a Growing Leadership Team", "operating-rhythm-for-leadership-teams", "Business Management",
     "Weekly, monthly and quarterly routines that keep priorities, metrics and accountability visible.",
     """<p>As a company grows, informal coordination stops working. An operating rhythm replaces ad-hoc meetings with predictable routines.</p>
<h2>Weekly: execution</h2><p>A short review of key metrics, blockers and commitments for the coming week.</p>
<h2>Monthly: performance</h2><p>Review financials, pipeline and delivery against plan, and adjust resources.</p>
<h2>Quarterly: priorities</h2><p>Agree three to five company priorities and the owners accountable for them.</p>
<p>The rhythm only works when the numbers come from systems, not from someone rebuilding a spreadsheet the night before.</p>""",
     ["Weekly meetings drive execution", "Monthly reviews track performance", "Quarterly sessions set priorities"]),
]

INSIGHTS = [
    ("The Real Cost of Disconnected Business Systems", "real-cost-of-disconnected-systems",
     "Duplicate data entry, reconciliation and delayed decisions add up. Here is how to estimate the cost in your business.",
     """<p>Disconnected systems rarely show up as a line item, which is why their cost is easy to ignore.</p>
<h2>Where the cost hides</h2><ul><li>Re-keying the same data into multiple tools</li><li>Month-end reconciliation between systems</li><li>Decisions delayed while reports are assembled</li><li>Errors that reach customers</li></ul>
<h2>Estimating it</h2><p>Multiply the weekly hours spent on each of these by a loaded hourly cost. Most leadership teams are surprised by the annual total.</p>"""),
    ("Choosing Between Off-the-Shelf and Custom Software", "off-the-shelf-vs-custom-software",
     "A decision framework based on process uniqueness, total cost of ownership and speed to value.",
     """<p>Off-the-shelf software is faster to deploy and cheaper to start. Custom software fits unique processes and becomes an asset you own.</p>
<h2>Choose off-the-shelf when</h2><p>Your process is standard, the vendor's roadmap matches your needs and configuration covers your requirements.</p>
<h2>Choose custom when</h2><p>The process is a competitive advantage, integrations are complex or licence costs grow faster than your team.</p>
<p>Many businesses combine both: a platform for standard processes, and custom components where they differentiate.</p>"""),
]

CHECKLIST_LINES = [
    "Business Automation Checklist",
    "",
    "1. List your ten most repetitive weekly tasks.",
    "2. Estimate hours spent on each per week.",
    "3. Mark tasks that follow clear, stable rules.",
    "4. Identify where data is entered more than once.",
    "5. Note approvals that wait on email replies.",
    "6. Name an owner for every candidate process.",
    "7. Define how failures will be detected and alerted.",
    "8. Choose one process to automate first.",
    "9. Set a success measure (time saved, errors reduced).",
    "10. Review results after two weeks before the next step.",
    "",
    "Need help prioritising? Book a free consultation on our website.",
]


def _page(title, slug, summary, body, **kw):
    return {"title": title, "slug": slug, "summary": summary, "body": body, **kw}


PAGES = [
    _page("About Us", "about-us", "A business systems consultancy that helps growing companies replace operational chaos with scalable systems.",
          """<p>We help small and mid-sized businesses design the systems behind their growth: CRM, automation, integrations, reporting and AI.</p>
<h2>What we believe</h2><p>Software is only valuable when it improves how a business executes. Every engagement starts from the outcome you need, then works back to the process and the technology.</p>
<h2>How we work</h2><p>We scope clearly, document assumptions and exclusions, and deliver in reviewable stages. The people who scope your project are the people who build it.</p>""",
          show_in_nav=True),
    _page("Our Approach", "our-approach", "Discovery, design, delivery and support: a structured method that keeps scope, cost and outcomes clear.",
          """<p>Our approach is built to reduce risk and keep you in control at every stage.</p>
<h2>1. Discovery</h2><p>We map your current processes, systems and goals with the people who do the work.</p>
<h2>2. Design</h2><p>We agree the target process, data model, scope and success measures in writing.</p>
<h2>3. Delivery</h2><p>We build in short iterations with regular demos so you can steer early.</p>
<h2>4. Launch and support</h2><p>We migrate data, train your team and refine after go-live.</p>"""),
    _page("Why Choose Us", "why-choose-us", "Practitioners who focus on business outcomes, clear scope and systems your team can own.",
          """<h2>Outcome first</h2><p>We start with the business problem, not the software feature list.</p>
<h2>Clear scope</h2><p>Deliverables, assumptions and exclusions are agreed before work begins, so there are no surprises.</p>
<h2>Built to be owned</h2><p>Documentation and training mean your team can run and extend the system confidently.</p>
<h2>Long-term partner</h2><p>We stay available after launch to help the system grow with your business.</p>"""),
    _page("Contact Us", "contact", "Tell us about your business and what you want to improve. We reply within one business day.", "",
          custom="contact"),
    _page("Consultation", "consultation", "Book a free, no-obligation consultation to discuss your business requirements.",
          "<p>In a 30-minute call we discuss your goals, current systems and the outcomes you need. You leave with clear next steps, whether or not we work together.</p>",
          custom="consultation"),
    _page("Industries We Serve", "industries-we-serve", "Systems and automation for the industries where operational discipline drives growth.", "",
          custom="industries"),
    _page("Our Expertise", "our-expertise", "CRM, business automation, custom software and AI, delivered by practitioners.",
          """<p>Our expertise spans the systems growing businesses rely on.</p>
<h2>CRM and Zoho</h2><p>Zoho CRM and Zoho One design, implementation, customisation and integration.</p>
<h2>Automation</h2><p>Workflow and process automation that removes manual work and improves consistency.</p>
<h2>Software development</h2><p>Custom web applications, APIs and Python and Django development.</p>
<h2>AI</h2><p>Practical AI integration with clear governance.</p>"""),
    _page("Careers", "careers", "Join a team that builds systems businesses rely on.",
          """<p>We are always interested in hearing from consultants, developers and analysts who care about building systems that work.</p>
<h2>How to apply</h2><p>Send your CV and a short note about a project you are proud of using the contact form, selecting "General inquiry".</p>"""),
    _page("Privacy Policy", "privacy-policy", "How this website collects, uses and protects personal information.",
          """<p><strong>Review this policy with your legal adviser before publishing. It describes how this website software handles data; your business practices may require additions.</strong></p>
<h2>Information we collect</h2><p>When you submit a form we store the details you provide (such as name, email, phone, company and message), the page you submitted it from and the time of submission.</p>
<h2>How we use it</h2><p>We use your information to respond to your request and, where you have asked, to send you resources you requested.</p>
<h2>Analytics</h2><p>This website records anonymous page views without cookies. IP addresses are not stored; a daily-changing one-way hash is used to count unique visits.</p>
<h2>Retention</h2><p>We keep enquiry records for as long as needed to respond and to maintain business records, then delete them.</p>
<h2>Your rights</h2><p>You can ask us to access, correct or delete your personal information by contacting us.</p>"""),
    _page("Terms and Conditions", "terms-and-conditions", "Terms that apply to the use of this website.",
          """<p><strong>Review these terms with your legal adviser before publishing.</strong></p>
<h2>Use of this website</h2><p>Content on this website is provided for general information and does not constitute professional advice for your specific situation.</p>
<h2>Intellectual property</h2><p>Unless stated otherwise, content on this website is owned by us and may not be reproduced without permission.</p>
<h2>Liability</h2><p>We take care to keep information accurate but do not guarantee it is complete or current.</p>
<h2>Contact</h2><p>Questions about these terms can be sent through our contact page.</p>"""),
]

FIELD = lambda key, label, ftype="text", maps="", required=False, width="full", choices="", placeholder="": dict(  # noqa: E731
    key=key, label=label, field_type=ftype, maps_to=maps, required=required, width=width, choices=choices, placeholder=placeholder)

BASIC = [FIELD("full_name", "Full name", maps="name", required=True, width="half"),
         FIELD("business_email", "Business email", "email", "email", True, "half"),
         FIELD("phone", "Phone number", "phone", "phone", False, "half"),
         FIELD("company", "Company name", maps="company", required=True, width="half")]
SIZE = "1-10 employees\n11-50 employees\n51-200 employees\n201-500 employees\n500+ employees"
BUDGET = "Under $5,000\n$5,000 - $15,000\n$15,000 - $50,000\n$50,000+\nNot sure yet"

LEAD_FORMS = [
    ("General inquiry", "general-inquiry", "general", "Send us a message", "Send message",
     BASIC + [FIELD("message", "Message", "textarea", "message", True)]),
    ("Request a consultation", "consultation-request", "consultation", "Request your free consultation", "Request consultation",
     BASIC + [FIELD("job_title", "Job title", maps="designation", width="half"),
              FIELD("company_size", "Company size", "select", width="half", choices=SIZE),
              FIELD("service", "Service interested in", "service", "interested_service"),
              FIELD("preferred_date", "Preferred date", "date", width="half"),
              FIELD("preferred_time", "Preferred time", "select", width="half", choices="Morning\nAfternoon\nEvening"),
              FIELD("challenges", "Current business challenges", "textarea", "message", True)]),
    ("Zoho CRM consultation", "zoho-crm-consultation", "zoho_crm", "Talk to a Zoho CRM specialist", "Request consultation",
     BASIC + [FIELD("current_crm", "Current CRM", "select", width="half", choices="None / spreadsheets\nZoho CRM\nSalesforce\nHubSpot\nOther"),
              FIELD("users", "Number of CRM users", "number", width="half"),
              FIELD("challenges", "What do you want to improve?", "textarea", "message", True)]),
    ("Business mentorship", "business-mentorship", "mentorship", "Apply for business mentorship", "Send application",
     BASIC + [FIELD("job_title", "Your role", maps="designation", width="half"),
              FIELD("company_size", "Company size", "select", width="half", choices=SIZE),
              FIELD("goals", "What would you like to achieve?", "textarea", "message", True)]),
    ("Project inquiry", "project-inquiry", "project", "Tell us about your project", "Send project details",
     BASIC + [FIELD("service", "Service", "service", "interested_service"),
              FIELD("budget", "Project budget", "select", width="half", choices=BUDGET),
              FIELD("timeline", "Desired timeline", "select", width="half", choices="As soon as possible\nWithin 3 months\n3-6 months\nJust exploring"),
              FIELD("details", "Project details", "textarea", "message", True)]),
    ("Service inquiry", "service-inquiry", "service", "Ask about this service", "Send inquiry",
     BASIC + [FIELD("service", "Service", "service", "interested_service", True),
              FIELD("message", "How can we help?", "textarea", "message", True)]),
    ("Free business assessment", "free-business-assessment", "assessment", "Get a free business assessment", "Request assessment",
     BASIC + [FIELD("industry", "Industry", width="half"), FIELD("company_size", "Company size", "select", width="half", choices=SIZE),
              FIELD("systems", "Systems you use today", "textarea"),
              FIELD("challenges", "Biggest operational challenge", "textarea", "message", True)]),
    ("Website audit request", "website-audit", "website_audit", "Request a website audit", "Request audit",
     BASIC + [FIELD("website", "Website URL", "url", required=True), FIELD("goals", "What should the website achieve?", "textarea", "message")]),
    ("Lead magnet download", "lead-magnet-download", "lead_magnet", "Get instant access", "Get instant access",
     [FIELD("full_name", "Full name", maps="name", required=True), FIELD("business_email", "Business email", "email", "email", True),
      FIELD("company", "Company name", maps="company")]),
    ("Free Zoho CRM audit", "zoho-crm-audit", "zoho_crm", "Request your free Zoho CRM audit", "Request my audit",
     BASIC + [FIELD("users", "Number of CRM users", "number", width="half"),
              FIELD("edition", "Zoho CRM edition", "select", width="half", choices="Standard\nProfessional\nEnterprise\nUltimate\nZoho One\nNot sure"),
              FIELD("issues", "What is not working today?", "textarea", "message", True)]),
    ("Newsletter", "newsletter", "newsletter", "", "Subscribe",
     [FIELD("email", "Email address", "email", "email", True, placeholder="you@company.com")]),
]
