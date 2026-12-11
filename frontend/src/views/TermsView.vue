<script setup>
import LegalPageShell from '../components/LegalPageShell.vue'
</script>

<template>
  <LegalPageShell
    eyebrow="Terms, Subscriptions & Refunds"
    title="Terms of Service & Billing Policy"
    subtitle="Terms governing institutional use of TAGAD, monthly school subscriptions, quota limits, grace periods, and refunds."
  >
    <article class="space-y-7 text-sm leading-relaxed text-gray-700">
      <section class="space-y-2">
        <h2 class="text-lg font-semibold text-gray-900">1. Institutional Scope &amp; Acceptance</h2>
        <p>
          By creating an account, registering an organization, or subscribing to a TAGAD monthly plan, you confirm that
          you are authorized to represent your school, college, or educational institution and agree to these Terms and
          our <RouterLink to="/privacy" class="font-semibold text-[var(--primary-dark)] hover:underline">Privacy Policy</RouterLink>.
          These Terms are governed by the laws of the Republic of the Philippines.
        </p>
      </section>

      <section class="space-y-2">
        <h2 class="text-lg font-semibold text-gray-900">2. Account Roles &amp; Institutional Responsibilities</h2>
        <ul class="list-disc pl-5 space-y-1.5">
          <li><strong>System Administrators</strong> manage platform-wide organizations, Organization Administrators, monthly plan configurations, and institutional payment approvals.</li>
          <li><strong>Organization Administrators</strong> manage their school’s classrooms, cameras, academic terms, schedules, teachers, edge processing stations, and monthly billing.</li>
          <li><strong>Teachers</strong> prepare and deliver classroom sessions, upload instructional slides, and review anonymized session analytics and reports.</li>
          <li><strong>School hardware &amp; privacy duties:</strong> Each subscribing school is responsible for securing its local edge workstation, camera network credentials, physical classroom camera placement, and classroom privacy notices in accordance with RA 10173.</li>
          <li><strong>Prohibited use:</strong> You may not attempt to repurpose TAGAD for student identity recognition, covert surveillance outside notified instructional spaces, unauthorized access to another organization’s data, or bypassing plan quotas.</li>
        </ul>
      </section>

      <section class="space-y-2">
        <h2 class="text-lg font-semibold text-gray-900">3. Monthly Subscriptions &amp; Quotas</h2>
        <p>
          TAGAD offers transparent prepaid monthly subscription tiers in Philippine Pesos (PHP), including a 30-day
          <strong>Pilot Trial</strong> and paid monthly plans (<strong>Starter</strong>, <strong>Standard</strong>, and
          <strong>Campus</strong>). Each plan specifies clear limits for active classrooms, active cameras, and active
          teachers. There are no hidden per-student fees.
        </p>
        <ul class="list-disc pl-5 space-y-1.5">
          <li><strong>Software-only pricing (hardware excluded):</strong> Monthly subscription fees cover TAGAD software access, AI engagement analytics, and reporting quotas only. Physical hardware—including the Edge AI processing server, classroom IP cameras, mounts, cabling, and network switches—is procured and maintained separately by the subscribing institution.</li>
          <li><strong>Early renewal:</strong> Paying for another month of your current active plan adds 30 days to your existing cycle end date so your institution never forfeits unused days.</li>
          <li><strong>Plan upgrades:</strong> Upgrading to a higher monthly tier applies the increased classroom, camera, and teacher limits immediately upon payment confirmation and begins a fresh 30-day cycle.</li>
          <li><strong>Quota enforcement:</strong> If your organization reaches its active classroom, camera, or teacher limit, new additions are blocked until you upgrade your plan or archive unused records.</li>
        </ul>
      </section>

      <section class="space-y-2">
        <h2 class="text-lg font-semibold text-gray-900">4. Payment Methods, 5-Day Grace Period &amp; Suspension</h2>
        <ul class="list-disc pl-5 space-y-1.5">
          <li><strong>Online Card Checkout (Stripe):</strong> Organization Administrators may pay monthly renewals directly via Stripe Checkout. Card numbers are processed exclusively by Stripe and never touch TAGAD servers.</li>
          <li><strong>Institutional Invoice / PO:</strong> Schools using bank transfers, checks, or purchase orders may submit an invoice request in <strong>Billing &amp; Plan</strong>. Subscriptions activate immediately once the System Administrator approves the verified payment.</li>
          <li><strong>5-day grace period (<code>Past Due</code>):</strong> If a monthly cycle expires before renewal is confirmed, your organization enters a 5-day grace period with renewal reminders so ongoing classes are not disrupted mid-week.</li>
          <li><strong>Suspension &amp; read-only history:</strong> If renewal remains unpaid after the grace period (or if an account is suspended for policy breach), starting new live monitoring sessions and adding new resources are paused. <strong>Your institution retains read-only access to completed historical analytics and PDF/CSV reports.</strong></li>
        </ul>
      </section>

      <section class="space-y-2">
        <h2 class="text-lg font-semibold text-gray-900">5. Cancellation &amp; Refund Policy</h2>
        <ul class="list-disc pl-5 space-y-1.5">
          <li><strong>No lock-in contracts:</strong> Monthly plans are prepaid per 30-day cycle and do not impose cancellation penalties. Simply choose not to renew before the next cycle if your institution wishes to stop service.</li>
          <li><strong>Pending institutional invoices:</strong> Unpaid invoice requests can be voided prior to approval at no charge.</li>
          <li><strong>Refund eligibility:</strong> Completed monthly payments are generally non-refundable once the 30-day cycle is active, except in cases of duplicate charges, verified billing errors, or confirmed platform outage preventing service use. Eligible refund requests submitted within <strong>14 calendar days</strong> of payment are refunded to the original payment method (or applied as a billing credit at the institution’s choice) within 5–10 business days.</li>
        </ul>
      </section>

      <section class="space-y-2">
        <h2 class="text-lg font-semibold text-gray-900">6. Instructional Content &amp; Limitations</h2>
        <p>
          Schools and teachers retain full ownership of all uploaded PDF/PPTX presentations and exported reports.
          TAGAD’s automated engagement metrics are classroom-level instructional support indicators—not individual
          student grades, attendance records, or disciplinary evidence. Frames where facial landmarks cannot be reliably
          extracted are transparently labeled <em>Unclassified</em> rather than presumed disengaged.
        </p>
      </section>

      <section class="space-y-2">
        <h2 class="text-lg font-semibold text-gray-900">7. Operator &amp; Institutional Support Contact</h2>
        <div class="rounded-xl border border-[var(--border)] bg-[var(--bg)]/60 p-4 text-xs space-y-1">
          <p class="font-semibold text-gray-900">TAGAD Platform Support &amp; Billing Inquiries</p>
          <p>TAGAD — Tracking Attention &amp; Gauging Audience Dynamics · Davao City, Philippines</p>
          <p>Email: <a href="mailto:support@tagad.edu.ph" class="font-semibold text-[var(--primary-dark)] hover:underline">support@tagad.edu.ph</a></p>
          <p>Privacy &amp; RA 10173 inquiries: see our <RouterLink to="/privacy" class="font-semibold text-[var(--primary-dark)] hover:underline">Privacy Policy</RouterLink>.</p>
        </div>
      </section>
    </article>
  </LegalPageShell>
</template>
