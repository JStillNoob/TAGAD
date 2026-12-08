<script setup>
import LegalPageShell from '../components/LegalPageShell.vue'
</script>

<template>
  <LegalPageShell
    eyebrow="Privacy & Data Protection"
    title="Privacy Policy"
    subtitle="How TAGAD protects classroom privacy, aligns with the Philippine Data Privacy Act of 2012 (Republic Act No. 10173), and minimizes institutional data collection."
  >
    <section
      class="rounded-2xl border border-[var(--border)] bg-[var(--primary-tint)]/45 p-5 space-y-1.5"
      aria-label="Privacy architecture summary"
    >
      <p class="text-sm font-semibold text-gray-900">Privacy-first Hybrid Edge-Cloud Guarantee</p>
      <p class="text-sm text-gray-700 leading-relaxed">
        Classroom camera streams are processed strictly in volatile memory (RAM) on the school’s local classroom edge
        workstation. Raw video, classroom audio, student face crops, facial landmarks, and temporary tracking IDs are
        never uploaded to cloud storage or stored in TAGAD’s database.
      </p>
    </section>

    <article class="space-y-7 text-sm leading-relaxed text-gray-700">
      <section class="space-y-2">
        <h2 class="text-lg font-semibold text-gray-900">1. Legal Framework &amp; Roles (RA 10173)</h2>
        <p>
          TAGAD is an institutional Business-to-Business (B2B) classroom analytics platform designed to align with the
          <strong>Data Privacy Act of 2012 (Republic Act No. 10173)</strong> and its Implementing Rules and Regulations.
          Each subscribing school or university acts as the <strong>Personal Information Controller (PIC)</strong> for its
          classroom operations and educator accounts, while TAGAD operates as the <strong>Personal Information Processor (PIP)</strong>
          providing anonymized classroom engagement reporting.
        </p>
      </section>

      <section class="space-y-2">
        <h2 class="text-lg font-semibold text-gray-900">2. Data TAGAD Never Collects or Persists</h2>
        <ul class="list-disc pl-5 space-y-1.5">
          <li><strong>No student personal identities:</strong> Students do not create accounts, sign in, or submit names, student numbers, emails, or facial recognition profiles.</li>
          <li><strong>No raw video or audio uploads:</strong> Live RTSP camera feeds remain inside the school’s local network and edge device RAM.</li>
          <li><strong>No stored biometric templates, face crops, or landmarks:</strong> Head detections and MediaPipe facial features are discarded immediately after each local inference cycle.</li>
          <li><strong>No persistent camera credentials in cloud APIs:</strong> Camera usernames, passwords, and RTSP URLs stay strictly in local ignored edge configuration files.</li>
          <li><strong>Temporary opt-in camera previews:</strong> When an authorized teacher activates the in-session Camera Preview to verify framing, transient preview frames are held only briefly in memory cache (3 seconds) and are never written to disk or PostgreSQL.</li>
        </ul>
      </section>

      <section class="space-y-2">
        <h2 class="text-lg font-semibold text-gray-900">3. Data TAGAD Stores</h2>
        <ul class="list-disc pl-5 space-y-1.5">
          <li><strong>Educator &amp; administrator accounts:</strong> Name, username, institutional email address, optional contact number, organization membership, role, and one-way hashed password.</li>
          <li><strong>Organization &amp; class configuration:</strong> School name, organization code, classrooms, academic terms, subjects, weekly schedules, edge station identifiers (stored with SHA-256 hashed keys), and non-secret camera labels/positions.</li>
          <li><strong>Instructional presentations &amp; reports:</strong> PDF/PPTX slide decks uploaded by authorized educators and generated session PDF/CSV analytics reports.</li>
          <li><strong>Anonymized engagement aggregates:</strong> 5-second slide-linked classroom counts (<em>Engaged</em>, <em>Attentive</em>, <em>Confused</em>, <em>Bored</em>, <em>Disengaged</em>, and <em>Unclassified</em>) plus aggregate confidence scores.</li>
          <li><strong>Subscription &amp; billing records:</strong> Monthly plan tier, cycle dates, invoice numbers, institutional payment references, and Stripe Checkout Session identifiers. TAGAD never sees or stores full credit or debit card numbers; online card entry is handled directly by Stripe.</li>
          <li><strong>Operational audit logs:</strong> Account, session, configuration, and billing audit entries (including IP address and timestamp) recorded in <code>SystemLog</code> for tenant security.</li>
        </ul>
      </section>

      <section class="space-y-2">
        <h2 class="text-lg font-semibold text-gray-900">4. Student &amp; Minor Classroom Consent</h2>
        <p>
          Classrooms using TAGAD may include learners under 18 years of age. Because TAGAD does not enroll students,
          collect personal student information, or perform biometric identification, no minor accounts are created on the
          platform. Subscribing schools and universities remain responsible for posting visible classroom privacy notices,
          informing students, parents, or guardians where required, and obtaining any institutional or guardian consent
          mandated by RA 10173, school policy, or DepEd/CHED guidelines before enabling classroom cameras.
        </p>
      </section>

      <section class="space-y-2">
        <h2 class="text-lg font-semibold text-gray-900">5. Strictly Necessary Cookies</h2>
        <p>
          TAGAD uses <strong>only strictly necessary cookies</strong> required to authenticate users and protect forms
          against cross-site request forgery:
        </p>
        <ul class="list-disc pl-5 space-y-1.5">
          <li><code>sessionid</code> — HttpOnly session cookie maintaining your signed-in account.</li>
          <li><code>csrftoken</code> — Security token validating state-changing requests.</li>
          <li><strong>Theme preference:</strong> Your light/dark display choice is saved locally in your browser’s <code>localStorage</code>.</li>
        </ul>
        <p>
          TAGAD does <strong>not</strong> load third-party advertising trackers, social pixels, or cross-site marketing cookies.
        </p>
      </section>

      <section class="space-y-2">
        <h2 class="text-lg font-semibold text-gray-900">6. Data Retention &amp; Deletion (Right to Erasure)</h2>
        <p>
          TAGAD enforces structured retention defaults via automated maintenance windows so data is not kept longer than needed:
        </p>
        <div class="responsive-data-scroll overflow-x-auto rounded-xl border border-[var(--border)]">
          <table class="app-data-table responsive-data-table w-full text-left text-sm">
            <thead>
              <tr>
                <th class="px-4 py-3">Record category</th>
                <th class="px-4 py-3">Default retention window</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <td data-label="Record category" data-primary class="px-4 py-3 font-semibold text-gray-900">Failed presentation uploads</td>
                <td data-label="Default retention window" class="px-4 py-3 text-gray-700">30 days</td>
              </tr>
              <tr>
                <td data-label="Record category" data-primary class="px-4 py-3 font-semibold text-gray-900">Anonymized engagement summaries</td>
                <td data-label="Default retention window" class="px-4 py-3 text-gray-700">180 days</td>
              </tr>
              <tr>
                <td data-label="Record category" data-primary class="px-4 py-3 font-semibold text-gray-900">Operational system audit logs</td>
                <td data-label="Default retention window" class="px-4 py-3 text-gray-700">180 days</td>
              </tr>
              <tr>
                <td data-label="Record category" data-primary class="px-4 py-3 font-semibold text-gray-900">Generated session PDF / CSV reports</td>
                <td data-label="Default retention window" class="px-4 py-3 text-gray-700">365 days</td>
              </tr>
            </tbody>
          </table>
        </div>
        <p>
          Educators may update their profile details in <strong>Settings</strong>. Organization Administrators may
          deactivate teacher accounts or archive classrooms, presentations, and sessions at any time. To request permanent
          deletion of an educator account or a complete organization erasure under RA 10173, an authorized Organization
          Administrator should contact the TAGAD System Administrator via the institutional support contact below.
        </p>
      </section>

      <section class="space-y-2">
        <h2 class="text-lg font-semibold text-gray-900">7. Security Safeguards &amp; Contact</h2>
        <p>
          TAGAD enforces role-based access control, strict tenant isolation across organizations, 12-character password
          validation, login/reset rate limiting, hashed per-station edge API keys, and HTTPS transport encryption in
          production deployments.
        </p>
        <div class="rounded-xl border border-[var(--border)] bg-[var(--bg)]/60 p-4 text-xs space-y-1">
          <p class="font-semibold text-gray-900">Data Protection &amp; Institutional Support Contact</p>
          <p>TAGAD Platform Administration · Davao City, Philippines</p>
          <p>Email: <a href="mailto:support@tagad.edu.ph" class="font-semibold text-[var(--primary-dark)] hover:underline">support@tagad.edu.ph</a></p>
          <p>Billing &amp; Terms questions: see the <RouterLink to="/terms" class="font-semibold text-[var(--primary-dark)] hover:underline">Terms of Service &amp; Billing Policy</RouterLink>.</p>
        </div>
      </section>
    </article>
  </LegalPageShell>
</template>
