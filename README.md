# devis

A small car insurance quote app (FastAPI) and the GitHub Actions pipeline that checks it on every push. I made it for a DevSecOps technical test. The app is simple on purpose, the interesting part is the pipeline.

## Run the app

You need Docker.

```bash
git clone https://github.com/Oudai-Gadhi/devis.git
cd devis
cp .env.example .env
```

Fill in the three values in `.env`. The password and the session key need at least 16 characters (`openssl rand -hex 32` gives a good key). Then:

```bash
docker compose up --build
```

The app is on http://localhost:8000. Log in with the user and password you put in `.env`.

The container runs as a normal user (uid 10001), its file system is read-only and it has no Linux capabilities. The base image is a slim Python image pinned by digest.

## The pipeline

It's all in [pipeline.yaml](.github/workflows/pipeline.yaml) and it starts on every push and pull request, there is nothing to launch by hand.

```mermaid
flowchart TD
    A[push / pull request] --> B[Gitleaks]
    B --> C[Semgrep]
    C --> K[Hadolint]
    K --> L[Checkov]
    L --> D[docker build]
    D --> E[Trivy]
    E --> F[Syft]
    F --> G[Grype]
    G --> H[summary + reports]
    H -->|only main, if nothing blocked| I[push to GHCR, sign with Cosign]
    H -->|if Gitleaks or Trivy blocked a push| J[open a GitHub issue]
```

The summary of a run is on its page in the Actions tab. The full reports are in the artifact at the bottom of the same page, kept for 90 days.

### What blocks and what doesn't

| Tool | Checks | Blocks? |
|---|---|---|
| Gitleaks | secrets in the code and the Git history | yes, on any secret |
| Trivy | vulnerabilities in the image | yes, on a critical one that has a fix |
| Syft | makes the SBOM | no |
| Grype | vulnerabilities in the SBOM | no |
| Semgrep | mistakes in the Python and JavaScript code | no |
| Hadolint | bad practices in the Dockerfile | no |
| Checkov | mistakes in the Terraform files | no |

A leaked secret in a public repo has to be treated as stolen, so I don't let any through. For Trivy, a critical vulnerability with a fix only needs an update, so there is no good reason to ship it. Grype mostly repeats Trivy, Semgrep can be wrong and Hadolint is mostly about good practice, so I read those reports but they don't stop anything.

When Gitleaks or Trivy blocks, the next tools still run. I wanted all the reports even when the run is red, because that's when they're useful.

The workflow only has `contents: read`. The publish job is separate because it needs more: `packages: write` to push the image and `id-token: write` for Cosign. The notify job only has `issues: write`.

## ISO 27001 / DORA

| Control | ISO 27001 (Annex A) | DORA | Evidence |
|---|---|---|---|
| Image vulnerabilities (Trivy) | A.8.8 Management of technical vulnerabilities | Article 25: testing of ICT tools and systems | `trivy.json` |
| Secret detection (Gitleaks) | A.5.17 Authentication information | Article 9: protection and prevention | `gitleaks.json` |
| SBOM (Syft) | A.5.9 Inventory of information and other associated assets | Article 8: identification | `sbom.cdx.json` |
| SBOM vulnerabilities (Grype) | A.8.8 Management of technical vulnerabilities | Article 25: testing of ICT tools and systems | `grype.json` |
| Code analysis (Semgrep) | A.8.28 Secure coding | Article 25: testing of ICT tools and systems | `semgrep.json` |
| Dockerfile check (Hadolint) | A.8.9 Configuration management | Article 25: testing of ICT tools and systems | `hadolint.json` |
| Terraform check (Checkov) | A.8.9 Configuration management | Article 25: testing of ICT tools and systems | `checkov.json` |
| Signed image (Cosign) | A.5.21 Security in the ICT supply chain | Article 9: protection and prevention | signature on GHCR |
| No root containers (Kyverno) | A.8.9 Configuration management | Article 9: protection and prevention | the policy file |
| Runtime alerts (Falco) | A.8.16 Monitoring activities | Article 10: detection | Falco logs |

I hesitated on  the SBOM with A.5.21.

## Bonus parts

### GitHub issue when the pipeline fails

When a push is blocked, the `notify` job opens an issue assigned to me with the link to the run, so I also get an email from GitHub.

### Exceptions for Trivy

If a critical vulnerability can't be fixed right away, it can be accepted for a limited time in [exceptions.yaml](exceptions.yaml), with a reason, an owner and an end date. After that date Trivy blocks again. It always stays in the full report. For now there is no exception.

### Signed image

If the checks pass on `main`, the image that was scanned is pushed to [GHCR](https://github.com/Oudai-Gadhi/devis/pkgs/container/devis-app). It is not built a second time. Cosign signs it in keyless mode, so I have no private key to protect.

### Kubernetes

I used minikube. From the project folder, with `.env` filled in:

```bash
minikube start
kubectl create secret generic devis-secrets --from-env-file=.env
kubectl apply -f k8s/deployment.yaml -f k8s/service.yaml
kubectl port-forward service/devis 8080:8000
```

Then open http://localhost:8080.

### Kyverno

[The policy](k8s/kyverno/require-non-root.yaml) refuses pods that don't set `runAsNonRoot: true`. I had to leave out the `falco` namespace, because Falco needs root to do its job.

```bash
helm repo add kyverno https://kyverno.github.io/kyverno/
helm install kyverno kyverno/kyverno --version 3.10.0 -n kyverno --create-namespace
kubectl wait -n kyverno --for=condition=Available deployment --all --timeout=300s
kubectl apply -f k8s/kyverno/require-non-root.yaml
```

### Falco

```bash
helm repo add falcosecurity https://falcosecurity.github.io/charts
helm install falco falcosecurity/falco -n falco --create-namespace --set tty=true --set driver.kind=modern_ebpf
kubectl logs -n falco -l app.kubernetes.io/name=falco -c falco -f
```

If you open a shell in the app from another terminal (`kubectl exec -it deployment/devis -- sh`), this shows up in the logs:

```text
Notice A shell was spawned in a container with an attached terminal
```

### AWS with Terraform

The terraform folder describes how the app could run on AWS. I didn't deploy it because i don't have an account for the moment.

- A public load balancer receives the HTTPS traffic and sends it to 2 or 3 EC2 instances in private subnets.
- The instances go out through a NAT gateway to pull the image from GHCR. Nobody can reach them from the internet.
- Their IAM role can do one thing: read the secret of the app.
- A private S3 bucket is ready for the reports. The pipeline doesn't send them there yet.

Checkov scans these files on every push. It still reports some points that I left for this demo, like the firewall for the load balancer (WAF), the access logs and my own encryption keys.

### Code and Dockerfile analysis

Semgrep checks the Python and JavaScript code, and Hadolint checks the Dockerfile. Both run on every push and pull request. They don't block the pipeline, their reports are in the artifact with the others.




## Demo

### Demo 1

I put an old version of `h11` (0.14.0, CVE-2025-43859) in the requirements. Trivy blocks the run, then I go back to 0.16.0 and it passes. Same for a key in gitleaks 

[Watch demo 1](https://youtu.be/AZd3eBgS3g8)

### Demo 2

Demo of some  bonus functionalities working correctly.

[Watch demo 2](https://youtu.be/JpGEeil2n-U)

## Questions
**1. Question 1**

Bloquer les vulnérabilités critiques avec un correctif car ils peuvent être patchés et corrigés par exemple dans notre cas pour la dépendance h11 0.14.0 il y a la version 0.16.0 qui est saine donc il y a comment se protéger. Sans correctif bloquer va juste arrêter les livraisons sans rien régler

S'il y a une vulnérabilité critique sans correctif je vois tout d'abord quelle version est affectée, la version précédente peut être pas affectée et elle a les mêmes capacités. Si ce n'est pas le cas on peut voir si l'endpoint affecté est public ou non et on calcule le risque. Si public et le risque est élevé on le teste dans un environnement isolé pour voir si son exploit est possible, si c'est le cas on peut l'isoler ou ajouter des mesures si le service est critique comme une authentification ou le rendre privé si possible. Si on accepte le risque on le note avec un responsable et une date pour le revoir

**2. Question 2**

Trivy pour analyser les vulnérabilités au niveau d'images et ses dépendances et les catégoriser de low à critical pour voir les priorités et les versions affectées alors que Syft permet de générer le SBOM qui contient tous les dépendances et les logiciels utilisés dans notre application pour qu'on ait une visibilité et Grype en général utilise le SBOM pour voir si ces logiciels sont vulnérables ou non

Trivy et Grype se recoupent parce qu'ils scannent en général les mêmes dépendances et chacun avec sa base de données donc Grype donne un deuxième avis

**3. Question 3**

Le SBOM est très utile dans ce cas parce que comme déjà mentionné en 2) il nous permet d'avoir une centralisation de tous les dépendances même celles qu'on n'a pas installé nous mêmes. Pour une vulnérabilité comme celle de Log4Shell on fait la recherche dans le SBOM de chaque build si cette version est présente dans notre application, si c'est le cas on fait les correctifs nécessaires. Mais le SBOM dit juste que la bibliothèque est présente et pas que la faille est exploitable donc il faut vérifier

## What I learned

**What I already knew:** I already knew how to use GitHub Actions  build pipelines  use tools like Trivy and Gitleaks and generate reports in a pipeline. I also know how to containerize an application, deploy it on Kubernetes using minikube and monitor it using Falco  building AWS infrastructure using Terraform is also already known.

**What was new for me:** Discovering Cosign, as it's the first time I used it. I felt like it made me master more the digest, tag and signature part. Also some tools like Hadolint and Kyverno: I got the chance to work on them hands-on instead of just theoretical learning. Also, using Checkov for infrastructure analysis is a first for me (I used Trivy for it before).

**What gave me trouble:**

- I think what gave me trouble most was the syntax errors I make from time to time in the pipeline file, for example `-v-` instead of `-v`, or a `/` instead of a `\` also syntax errors on terraform file as i can't always remember the fields names exactly in terrafom
- Also the Cosign part: how the digest and signature work took me some time to understand well.

**What I'd like to explore:** 

With more time, I'd like to learn more about ISO 27001 and DORA because I feel like I  don't know every control and article yet I'd assure CD on kubernetes with argo CD , I'd store the reports outside GitHub (an S3 bucket if i had one), since they are deleted after 90 days. I'd add kyverno policies for example for the image in deployment has to be signed also i would add automation for falco alerts so any alert gets automatically sent to  slack for example . I can put a WAF on the ALB with custom rules, and CloudWatch alarms on suspicious traffic that send a notification by email (SNS) or to Slack (with a Lambda function). Also i would work on system hardening using CIS benchmark . build a golden image (AMI) for the EC2 instances  with Docker already installed and the system already hardened, so that new instances start faster and are all the same. and much more ..

## AI usage

I used ChatGPT free for the app dev part, as it is mentioned that it is unnecessary to waste time on it. I also used it whenever I encountered syntax errors in the Kyverno file and for the Cosign part of the GitHub Actions workflow and some of the pipeline.yaml in general, as it's the first time I use cosign and kyverno tools practically.I used ChatGPT free also for terraform syntax as when validating locally gave me some syntax errors . It also helped me make the graphic part of the README so it looks cool :)

