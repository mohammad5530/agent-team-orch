# Patterns

Skeletons for common screens. Install the names in each heading, then read each item's docs page (https://ui.knowns.dev/docs/<name>) for the full props; the props below are a starting point, not the whole API. Paths assume the `@/` alias. Data and handlers are the project's own.

## Agent dashboard

`npx knowns-ui@latest add app-shell page-header agent-graph tool-call-card -y`

```tsx
import { AppShell } from "@/components/ui/knowns/blocks/app-shell/app-shell";
import { PageHeader } from "@/components/ui/knowns/blocks/page-header";
import { AgentGraph } from "@/components/ui/knowns/agent-graph/agent-graph";
import { ToolCallCard } from "@/components/ui/knowns/tool-call-card/tool-call-card";

export function RunPage({ run, nav, calls }) {
  return (
    <AppShell nav={nav} active="runs">              {/* sidebar, breadcrumb and search come from the shell */}
      <PageHeader title={run.title} status={{ label: run.state }} />
      <AgentGraph run={run} />                     {/* one run: agents, hand-offs, spend */}
      {calls.map((c) => <ToolCallCard key={c.id} span={c} />)}
    </AppShell>
  );
}
```

## Chat

`npx knowns-ui@latest add screen-chat -y` for the whole screen, or `chat-composer`, `thinking-state` and `tool-call-card` to build your own.

```tsx
import { ChatApp } from "@/components/ui/knowns/blocks/chat-app/chat-app";

export function Chat({ conversations, activeId, messages, busy, send, stop }) {
  return (
    <ChatApp
      conversations={conversations}   // sidebar list
      activeId={activeId}
      messages={messages}             // the thread, streamed parts included
      busy={busy}                     // shows the stop button and the thinking state
      onSend={send}
      onStop={stop}
    />
  );
}
```

## Settings and auth

`npx knowns-ui@latest add settings-layout settings-profile settings-security auth-page auth-card -y`

```tsx
import { SettingsLayout } from "@/components/ui/knowns/blocks/settings/settings-layout";
import { ProfileSettings } from "@/components/ui/knowns/blocks/settings/settings-profile";
import { AuthPage } from "@/components/ui/knowns/blocks/auth/auth-page";
import { AuthCard } from "@/components/ui/knowns/blocks/auth/auth-card";

export function Settings({ sections, active, setActive, profile, saveProfile }) {
  return (
    <SettingsLayout sections={sections} active={active} onActiveChange={setActive}>
      <ProfileSettings value={profile} onSave={saveProfile} />   {/* one panel per section */}
    </SettingsLayout>
  );
}

export function SignIn() {
  return (
    <AuthPage variant="centered">
      <AuthCard mode="sign-in" />       {/* wire the form to your auth provider */}
    </AuthPage>
  );
}
```

## Marketing page

`npx knowns-ui@latest add site-header hero feature-grid pricing-plans faq-section cta-section site-footer -y`

```tsx
import { SiteHeader } from "@/components/ui/knowns/blocks/site/site-header";
import { HeroCentered } from "@/components/ui/knowns/blocks/marketing/hero";
import { FeatureGrid } from "@/components/ui/knowns/blocks/marketing/feature-grid";
import { PricingPlans } from "@/components/ui/knowns/blocks/pricing/pricing-plans";
import { FaqSection } from "@/components/ui/knowns/blocks/marketing/faq-section";
import { CTASection } from "@/components/ui/knowns/blocks/marketing/cta-section";
import { SiteFooter } from "@/components/ui/knowns/blocks/site/site-footer";

export function Landing({ nav, features, plans, faqs, columns }) {
  return (
    <>
      <SiteHeader brand="Acme" nav={nav} />
      <main>
        <HeroCentered title="..." lead="..." primary={{ label: "Start", href: "/signup" }} />
        <FeatureGrid title="..." features={features} />
        <PricingPlans plans={plans} />
        <FaqSection items={faqs} />
        <CTASection title="..." primary={{ label: "Start", href: "/signup" }} />
      </main>
      <SiteFooter brand="Acme" columns={columns} />
    </>
  );
}
```

Use real copy from the user or the product, never lorem ipsum, and one hero per page.
