'use client';

import Link from 'next/link';
import { Button } from '@/components/ui/button';
import { ArrowRight, Eye, Layers, FileText, ClipboardCheck } from 'lucide-react';

export default function HomePage() {
  return (
    <div className="min-h-screen bg-gradient-to-b from-background via-background to-secondary/5">
      {/* Header Navigation */}
      <header className="sticky top-0 z-40 bg-background/95 backdrop-blur supports-[backdrop-filter]:bg-background/60 border-b border-border">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="flex items-center justify-between h-16">
            <div className="flex items-center gap-2">
              <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-primary to-accent flex items-center justify-center">
                <Eye className="w-5 h-5 text-background" />
              </div>
              <span className="text-xl font-bold text-foreground">Off-by-One 2.0</span>
            </div>
            <Link href="/login">
              <Button className="gap-2">
                Sign In
                <ArrowRight className="w-4 h-4" />
              </Button>
            </Link>
          </div>
        </div>
      </header>

      {/* Hero Section */}
      <section className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-20 sm:py-28">
        <div className="text-center space-y-8">
          <div className="inline-flex items-center gap-2 px-4 py-2 bg-accent/10 text-accent rounded-full border border-accent/20">
            <span className="w-2 h-2 rounded-full bg-accent"></span>
            <span className="text-sm font-medium">Research & Decision-Support Platform</span>
          </div>

          <h1 className="text-4xl sm:text-5xl lg:text-6xl font-bold tracking-tight text-foreground">
            Diabetic Retinopathy
            <br />
            <span className="bg-gradient-to-r from-primary to-accent bg-clip-text text-transparent">
              Screening & Explainable AI
            </span>
          </h1>

          <p className="text-lg sm:text-xl text-muted-foreground max-w-3xl mx-auto leading-relaxed">
            AI-assisted retinal fundus research analysis built on a pretrained PyTorch EfficientNet-B0
            ordinal regression model, OpenCV preprocessing, and Grad-CAM visual explanations, paired
            with a structured clinician review workflow.
          </p>

          <div className="flex flex-col sm:flex-row gap-4 justify-center items-center pt-4">
            <Link href="/login">
              <Button size="lg" className="gap-2 group">
                Get Started
                <ArrowRight className="w-4 h-4 group-hover:translate-x-1 transition-transform" />
              </Button>
            </Link>
            <a href="#features">
              <Button variant="outline" size="lg">
                Learn More
              </Button>
            </a>
          </div>
        </div>
      </section>

      {/* Features Section */}
      <section id="features" className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-16 sm:py-24">
        <div className="text-center mb-16">
          <h2 className="text-3xl sm:text-4xl font-bold text-foreground mb-4">
            Research Workflow Capabilities
          </h2>
          <p className="text-lg text-muted-foreground max-w-2xl mx-auto">
            Transparent deep learning inference, explainability, and clinician verification
          </p>
        </div>

        <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-6">
          <div className="group rounded-xl border border-border bg-card p-8 hover:border-primary/50 hover:shadow-lg transition-all">
            <div className="w-12 h-12 rounded-lg bg-primary/10 flex items-center justify-center mb-4">
              <Eye className="w-6 h-6 text-primary" />
            </div>
            <h3 className="font-semibold text-foreground mb-2">Five-Grade ICDR Severity</h3>
            <p className="text-sm text-muted-foreground">
              Maps continuous ordinal regression scores across No DR, Mild, Moderate, Severe, and Proliferative DR.
            </p>
          </div>

          <div className="group rounded-xl border border-border bg-card p-8 hover:border-primary/50 hover:shadow-lg transition-all">
            <div className="w-12 h-12 rounded-lg bg-primary/10 flex items-center justify-center mb-4">
              <Layers className="w-6 h-6 text-primary" />
            </div>
            <h3 className="font-semibold text-foreground mb-2">Grad-CAM Explainability</h3>
            <p className="text-sm text-muted-foreground">
              Interactive retinal viewer with zoom, pan, and adjustable Grad-CAM spatial overlays.
            </p>
          </div>

          <div className="group rounded-xl border border-border bg-card p-8 hover:border-primary/50 hover:shadow-lg transition-all">
            <div className="w-12 h-12 rounded-lg bg-primary/10 flex items-center justify-center mb-4">
              <ClipboardCheck className="w-6 h-6 text-primary" />
            </div>
            <h3 className="font-semibold text-foreground mb-2">Clinician Review</h3>
            <p className="text-sm text-muted-foreground">
              Independent clinician grading and notes stored alongside preserved model predictions.
            </p>
          </div>

          <div className="group rounded-xl border border-border bg-card p-8 hover:border-primary/50 hover:shadow-lg transition-all">
            <div className="w-12 h-12 rounded-lg bg-primary/10 flex items-center justify-center mb-4">
              <FileText className="w-6 h-6 text-primary" />
            </div>
            <h3 className="font-semibold text-foreground mb-2">Structured PDF Reports</h3>
            <p className="text-sm text-muted-foreground">
              Downloadable PDF reports combining metadata, ordinal severity outputs, Grad-CAM, and clinician notes.
            </p>
          </div>
        </div>
      </section>

      {/* Research Overview Section */}
      <section className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-16">
        <div className="grid sm:grid-cols-3 gap-8 sm:gap-12 text-center">
          <div>
            <div className="text-3xl sm:text-4xl font-bold text-primary mb-2">5 Grades</div>
            <p className="text-muted-foreground">ICDR Severity Scale</p>
          </div>
          <div>
            <div className="text-3xl sm:text-4xl font-bold text-primary mb-2">EfficientNet-B0</div>
            <p className="text-muted-foreground">Ordinal Regression + Grad-CAM</p>
          </div>
          <div>
            <div className="text-3xl sm:text-4xl font-bold text-primary mb-2">Private Storage</div>
            <p className="text-muted-foreground">Role-Based Access & Audit Trail</p>
          </div>
        </div>
      </section>

      {/* Disclaimer CTA Section */}
      <section className="max-w-4xl mx-auto px-4 sm:px-6 lg:px-8 py-16 sm:py-24">
        <div className="rounded-2xl bg-gradient-to-br from-primary/20 to-accent/20 border border-primary/30 p-10 sm:p-14 text-center">
          <h2 className="text-2xl sm:text-3xl font-bold text-foreground mb-4">
            Research & Decision-Support Software
          </h2>
          <p className="text-base text-muted-foreground mb-8 max-w-2xl mx-auto">
            Off-by-One 2.0 is a Research Use Only platform for educational and decision-support workflows.
            It is not clinically validated, not intended for autonomous diagnosis, and all model outputs
            require independent clinician interpretation.
          </p>
          <Link href="/login">
            <Button size="lg" className="gap-2">
              Access Platform
              <ArrowRight className="w-4 h-4" />
            </Button>
          </Link>
        </div>
      </section>

      {/* Footer */}
      <footer className="border-t border-border bg-card/50 py-10">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="text-center text-sm text-muted-foreground">
            <p>Off-by-One 2.0 — Diabetic Retinopathy Screening & Explainable AI</p>
            <p className="mt-2">For Research and Educational Decision-Support Use Only</p>
          </div>
        </div>
      </footer>
    </div>
  );
}
