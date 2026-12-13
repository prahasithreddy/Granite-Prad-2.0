import type { FormEvent } from 'react';
import { ErrorNotice, Field, SubmitButton } from '../../components/ui';
import { useAction } from '../../lib/query';
import type { Contact, ContactInput } from '../../types';

export function ContactForm({ buyerId, onClose }: { buyerId: string; onClose: () => void }) {
  const mutation = useAction<ContactInput, Contact>(`/buyers/${encodeURIComponent(buyerId)}/contacts`, 'POST', onClose);
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const text = (key: string) => String(form.get(key) ?? '').trim();
    const emailVal = text('email') || null;
    const phoneVal = text('phone');
    const socialVal = text('social_url');
    const addressVal = text('address');
    const payload: ContactInput = {
      name: text('name'),
      email: emailVal,
      role: text('role'),
      source_url: text('source_url'),
    };
    if (phoneVal) {
      payload.phone = phoneVal;
    }
    if (socialVal) {
      payload.social_url = socialVal;
      if (socialVal.includes('linkedin')) payload.social_platform = 'linkedin';
      else if (socialVal.includes('whatsapp') || socialVal.includes('wa.me')) payload.social_platform = 'whatsapp';
      else if (socialVal.includes('facebook')) payload.social_platform = 'facebook';
      else if (socialVal.includes('instagram')) payload.social_platform = 'instagram';
      else if (socialVal.includes('twitter') || socialVal.includes('x.com')) payload.social_platform = 'twitter';
      else if (socialVal.includes('youtube')) payload.social_platform = 'youtube';
      else if (socialVal.includes('pinterest')) payload.social_platform = 'pinterest';
    }
    if (addressVal) {
      payload.address = addressVal;
    }
    mutation.mutate(payload);
  }
  return <form className="form-stack" onSubmit={submit}>
    <p className="notice">Record a public email address, phone number, social media account, or address found on the company's verified website or materials.</p>
    <ErrorNotice error={mutation.error} />
    <Field label="Contact name"><input name="name" placeholder="e.g. Shweta Patel" /></Field>
    <Field label="Role / Designation"><input name="role" placeholder="e.g. Manager, Procurement" /></Field>
    <Field label="Phone number"><input name="phone" type="tel" placeholder="e.g. +91 8047633011" /></Field>
    <Field label="Email address"><input name="email" type="email" placeholder="e.g. contact@example.com" /></Field>
    <Field label="Social link / WhatsApp"><input name="social_url" type="url" placeholder="e.g. https://linkedin.com/... or https://wa.me/..." /></Field>
    <Field label="Physical address"><input name="address" placeholder="e.g. Unit 10, Industrial Area, City..." /></Field>
    <Field label="Source URL"><input name="source_url" type="url" pattern="https?://.+" required placeholder="https://" /></Field>
    <div className="form-actions">
      <button className="button secondary" type="button" onClick={onClose}>Cancel</button>
      <SubmitButton pending={mutation.isPending}>Add contact</SubmitButton>
    </div>
  </form>;
}