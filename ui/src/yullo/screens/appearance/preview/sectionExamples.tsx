import { ArrowUpRight } from 'lucide-react'
import cove from '../../../assets/landing/cove.webp'
import traveller from '../../../assets/landing/traveller.webp'

// These are visual placeholders only. They never enter the draft or the upload library.
const gallery = [cove, traveller].map(src => (
  <figure className="ys-photo" key={src}><img src={src} alt="" /></figure>
))
const subspaces = ['Travel journal', 'Photo walks'].map((title, index) => (
  <div key={title} className="ys-page">
    <img src={index ? traveller : cove} alt="" />
    <span><small>Subspace</small>{title}</span><ArrowUpRight size={18} />
  </div>
))
const text = ['A short introduction goes here.', 'Add another block to tell more of your story.'].map(line => (
  <p className="ys-text" key={line}>{line}</p>
))
export const sectionExamples = {
  gallery, subspaces, text,
  collection: [gallery[0], <p className="ys-text" key="note">Notes from the coast</p>, subspaces[0]],
}
