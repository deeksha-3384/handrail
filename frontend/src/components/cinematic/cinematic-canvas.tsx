"use client";

import { useEffect, useRef } from "react";
import * as THREE from "three";
import gsap from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";

gsap.registerPlugin(ScrollTrigger);

export function CinematicCanvas() {
  const containerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;

    const scene = new THREE.Scene();
    scene.background = new THREE.Color("#06070B");
    scene.fog = new THREE.FogExp2("#06070B", 0.03);

    const camera = new THREE.PerspectiveCamera(
      38,
      window.innerWidth / window.innerHeight,
      0.1,
      100
    );
    camera.position.set(0, 0.25, 9.2);

    const renderer = new THREE.WebGLRenderer({
      antialias: true,
      powerPreference: "high-performance",
    });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 1.5));
    renderer.setSize(window.innerWidth, window.innerHeight);
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.45;
    container.appendChild(renderer.domElement);

    // Studio lighting: hemisphere fill + strong crown rim + warm front key + crimson/amber side rims
    const hemiLight = new THREE.HemisphereLight("#FAF6EC", "#121726", 1.2);
    scene.add(hemiLight);

    const crownRim = new THREE.DirectionalLight("#FAF6EC", 3.4);
    crownRim.position.set(0, 7, 3.2);
    scene.add(crownRim);

    const frontKey = new THREE.DirectionalLight("#FFE8C8", 1.7);
    frontKey.position.set(-2.2, 3.2, 6.5);
    scene.add(frontKey);

    const cursorLight = new THREE.PointLight("#F5A524", 38, 18);
    cursorLight.position.set(1.2, 1.4, 4.5);
    scene.add(cursorLight);

    const leftRim = new THREE.PointLight("#E5484D", 24, 22);
    leftRim.position.set(-3.4, 0.5, 2.2);
    scene.add(leftRim);

    const rightRim = new THREE.PointLight("#F5A524", 28, 22);
    rightRim.position.set(3.4, 0.5, 2.2);
    scene.add(rightRim);

    // Sculpted Glossy-Obsidian Sentinel Bust
    const bustGroup = new THREE.Group();
    bustGroup.position.set(0, -0.35, 0);
    scene.add(bustGroup);

    const visorMat = new THREE.MeshPhysicalMaterial({
      color: "#161B28",
      emissive: "#0B0F18",
      emissiveIntensity: 0.45,
      roughness: 0.13,
      metalness: 0.85,
      clearcoat: 1.0,
      clearcoatRoughness: 0.06,
    });

    const matteSuitMat = new THREE.MeshStandardMaterial({
      color: "#1C2232",
      emissive: "#090C14",
      emissiveIntensity: 0.35,
      roughness: 0.34,
      metalness: 0.72,
    });

    const strapMat = new THREE.MeshStandardMaterial({
      color: "#293145",
      emissive: "#0E121C",
      emissiveIntensity: 0.3,
      roughness: 0.24,
      metalness: 0.85,
    });

    const amberCoreMat = new THREE.MeshBasicMaterial({
      color: "#FFB838",
    });

    const glintMat = new THREE.MeshBasicMaterial({
      color: "#FFF1D6",
    });

    // Tapered humanoid visor head
    const headGeo = new THREE.SphereGeometry(1.0, 56, 56);
    const posAttr = headGeo.attributes.position;
    for (let i = 0; i < posAttr.count; i++) {
      let x = posAttr.getX(i);
      const y = posAttr.getY(i);
      let z = posAttr.getZ(i);

      x *= 0.82;
      z *= 0.92;
      if (y < 0) {
        const taper = 1 + y * 0.28;
        x *= taper;
        z *= 1 + y * 0.2;
      }
      posAttr.setXYZ(i, x, y * 1.18, z);
    }
    headGeo.computeVertexNormals();

    const headMesh = new THREE.Mesh(headGeo, visorMat);
    headMesh.position.set(0, 1.32, 0.06);
    bustGroup.add(headMesh);

    // Center sagittal helmet seam
    const seamGeo = new THREE.BoxGeometry(0.032, 1.42, 0.96);
    const seamMesh = new THREE.Mesh(seamGeo, strapMat);
    seamMesh.position.set(0, 1.78, 0.04);
    bustGroup.add(seamMesh);

    // Twin subtle crown specular points
    const glintGeo = new THREE.SphereGeometry(0.018, 12, 12);
    const leftGlint = new THREE.Mesh(glintGeo, glintMat);
    leftGlint.position.set(-0.24, 1.78, 0.82);
    const rightGlint = new THREE.Mesh(glintGeo, glintMat);
    rightGlint.position.set(0.24, 1.78, 0.82);
    bustGroup.add(leftGlint, rightGlint);

    // Ear pods + glowing amber temple slits
    const podGeo = new THREE.BoxGeometry(0.14, 0.5, 0.34);
    const leftPod = new THREE.Mesh(podGeo, matteSuitMat);
    leftPod.position.set(-0.82, 1.18, 0.06);
    const rightPod = new THREE.Mesh(podGeo, matteSuitMat);
    rightPod.position.set(0.82, 1.18, 0.06);
    bustGroup.add(leftPod, rightPod);

    const earSlitGeo = new THREE.BoxGeometry(0.036, 0.3, 0.1);
    const leftSlit = new THREE.Mesh(earSlitGeo, amberCoreMat);
    leftSlit.position.set(-0.89, 1.16, 0.14);
    const rightSlit = new THREE.Mesh(earSlitGeo, amberCoreMat);
    rightSlit.position.set(0.89, 1.16, 0.14);
    bustGroup.add(leftSlit, rightSlit);

    // Tapered neck & collar
    const neckGeo = new THREE.CylinderGeometry(0.42, 0.54, 0.92, 36);
    const neckMesh = new THREE.Mesh(neckGeo, matteSuitMat);
    neckMesh.position.set(0, 0.16, -0.02);
    bustGroup.add(neckMesh);

    const collarGeo = new THREE.CylinderGeometry(0.58, 0.66, 0.22, 36);
    const collarMesh = new THREE.Mesh(collarGeo, strapMat);
    collarMesh.position.set(0, -0.18, 0.02);
    bustGroup.add(collarMesh);

    // Tailored dark shoulders + tactical harness straps + vertical amber chest core
    const torsoGeo = new THREE.CylinderGeometry(1.38, 1.78, 1.85, 44);
    torsoGeo.scale(1.16, 1.0, 0.55);
    const torsoMesh = new THREE.Mesh(torsoGeo, matteSuitMat);
    torsoMesh.position.set(0, -1.08, -0.05);
    bustGroup.add(torsoMesh);

    const strapGeo = new THREE.BoxGeometry(0.15, 1.38, 0.14);
    const leftStrap = new THREE.Mesh(strapGeo, strapMat);
    leftStrap.position.set(-0.62, -0.78, 0.68);
    leftStrap.rotation.z = -0.24;
    leftStrap.rotation.x = -0.12;

    const rightStrap = new THREE.Mesh(strapGeo, strapMat);
    rightStrap.position.set(0.62, -0.78, 0.68);
    rightStrap.rotation.z = 0.24;
    rightStrap.rotation.x = -0.12;
    bustGroup.add(leftStrap, rightStrap);

    const chestBarGeo = new THREE.BoxGeometry(0.06, 0.64, 0.08);
    const chestBar = new THREE.Mesh(chestBarGeo, amberCoreMat);
    chestBar.position.set(0, -0.84, 0.78);
    bustGroup.add(chestBar);

    // Optional photorealistic render override if sentinel-bust.webp exists
    const loader = new THREE.TextureLoader();
    let customPlane: THREE.Mesh | null = null;
    loader.load(
      "/images/hero/sentinel-bust.webp",
      (tex) => {
        tex.colorSpace = THREE.SRGBColorSpace;
        bustGroup.visible = false;
        const geo = new THREE.PlaneGeometry(5.5, 6.9);
        const mat = new THREE.MeshBasicMaterial({
          map: tex,
          transparent: true,
          blending: THREE.AdditiveBlending,
          depthWrite: false,
        });
        customPlane = new THREE.Mesh(geo, mat);
        customPlane.position.set(0, -0.15, 0.2);
        scene.add(customPlane);
      },
      undefined,
      () => {
        // Keep sculpted 3D sentinel visible
      }
    );

    const tl = gsap.timeline({
      scrollTrigger: {
        trigger: "#cinematic-scroll-root",
        start: "top top",
        end: "50% top",
        scrub: 1.1,
      },
    });

    tl.to(camera.position, { z: 11.4, y: -0.5, duration: 1, ease: "power1.inOut" }, 0)
      .to(bustGroup.position, { y: -2.2, z: -2.2, duration: 1, ease: "power1.inOut" }, 0);

    const mouse = { x: 0, y: 0, targetX: 0, targetY: 0 };
    const onMouseMove = (e: MouseEvent) => {
      mouse.targetX = (e.clientX / window.innerWidth - 0.5) * 2;
      mouse.targetY = -(e.clientY / window.innerHeight - 0.5) * 2;
    };
    window.addEventListener("mousemove", onMouseMove);

    const onResize = () => {
      camera.aspect = window.innerWidth / window.innerHeight;
      camera.updateProjectionMatrix();
      renderer.setSize(window.innerWidth, window.innerHeight);
    };
    window.addEventListener("resize", onResize);

    let rafId = 0;
    const animate = () => {
      rafId = requestAnimationFrame(animate);

      mouse.x += (mouse.targetX - mouse.x) * 0.055;
      mouse.y += (mouse.targetY - mouse.y) * 0.055;

      bustGroup.rotation.y = mouse.x * 0.22;
      bustGroup.rotation.x = -mouse.y * 0.1;
      headMesh.rotation.y = mouse.x * 0.12;
      headMesh.rotation.x = -mouse.y * 0.07;

      if (customPlane) {
        customPlane.rotation.y = mouse.x * 0.12;
        customPlane.rotation.x = -mouse.y * 0.06;
      }

      cursorLight.position.x = mouse.x * 4.2;
      cursorLight.position.y = mouse.y * 3.0;

      renderer.render(scene, camera);
    };
    animate();

    return () => {
      cancelAnimationFrame(rafId);
      window.removeEventListener("mousemove", onMouseMove);
      window.removeEventListener("resize", onResize);
      tl.kill();
      ScrollTrigger.getAll().forEach((st) => st.kill());
      headGeo.dispose();
      seamGeo.dispose();
      glintGeo.dispose();
      podGeo.dispose();
      earSlitGeo.dispose();
      neckGeo.dispose();
      collarGeo.dispose();
      torsoGeo.dispose();
      strapGeo.dispose();
      chestBarGeo.dispose();
      visorMat.dispose();
      matteSuitMat.dispose();
      strapMat.dispose();
      amberCoreMat.dispose();
      glintMat.dispose();
      renderer.dispose();
      if (renderer.domElement.parentNode === container) {
        container.removeChild(renderer.domElement);
      }
    };
  }, []);

  return (
    <div
      ref={containerRef}
      aria-hidden="true"
      className="pointer-events-none fixed inset-0 z-10"
    >
      <div className="absolute inset-0 bg-gradient-to-b from-transparent via-transparent to-[#06070B]" />
    </div>
  );
}