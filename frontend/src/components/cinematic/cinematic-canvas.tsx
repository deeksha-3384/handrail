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
    scene.background = new THREE.Color("#0B1020");
    scene.fog = new THREE.FogExp2("#0B1020", 0.042);

    const camera = new THREE.PerspectiveCamera(
      45,
      window.innerWidth / window.innerHeight,
      0.1,
      100
    );
    camera.position.set(0, 0.2, 12);

    const renderer = new THREE.WebGLRenderer({
      antialias: true,
      powerPreference: "high-performance",
    });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 1.5));
    renderer.setSize(window.innerWidth, window.innerHeight);
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.15;
    container.appendChild(renderer.domElement);

    const ambientLight = new THREE.AmbientLight("#FAF6EC", 0.35);
    scene.add(ambientLight);

    const cursorLight = new THREE.PointLight("#F5A524", 18, 22);
    cursorLight.position.set(2, 2, 6);
    scene.add(cursorLight);

    const redRimLight = new THREE.PointLight("#E5484D", 14, 24);
    redRimLight.position.set(-4, -1.5, 3);
    scene.add(redRimLight);

    const loader = new THREE.TextureLoader();
    const planes: THREE.Mesh[] = [];

    const addLayerPlane = (
      url: string,
      width: number,
      height: number,
      z: number,
      opacity: number,
      additive = true
    ) => {
      const geo = new THREE.PlaneGeometry(width, height);
      const mat = new THREE.MeshBasicMaterial({
        transparent: true,
        opacity: 0,
        blending: additive ? THREE.AdditiveBlending : THREE.NormalBlending,
        depthWrite: false,
      });
      const mesh = new THREE.Mesh(geo, mat);
      mesh.position.set(0, 0, z);
      scene.add(mesh);
      planes.push(mesh);

      loader.load(
        url,
        (tex) => {
          tex.colorSpace = THREE.SRGBColorSpace;
          mat.map = tex;
          mat.opacity = opacity;
          mat.needsUpdate = true;
        },
        undefined,
        () => {
          mat.opacity = 0;
        }
      );

      return mesh;
    };

    const farLayer = addLayerPlane("/images/cinematic/layer-far.webp", 26, 14.6, -10, 0.75, true);
    const midLayer = addLayerPlane("/images/cinematic/layer-mid.webp", 20, 11.2, -4, 0.6, true);
    const robotLayer = addLayerPlane(
      "/images/hero/guardian-robot.png",
      5.2,
      5.2,
      1.5,
      0.92,
      false
    );
    robotLayer.position.set(2.2, -0.1, 1.5);
    const nearLayer = addLayerPlane("/images/cinematic/layer-near.webp", 16, 9, 5.5, 0.45, true);

    const grid = new THREE.GridHelper(44, 44, "#E5484D", "#1E2942");
    grid.position.y = -3.2;
    (grid.material as THREE.Material).transparent = true;
    (grid.material as THREE.Material).opacity = 0.25;
    scene.add(grid);

    const particleCount = 450;
    const positions = new Float32Array(particleCount * 3);
    const colors = new Float32Array(particleCount * 3);
    const amber = new THREE.Color("#F5A524");
    const red = new THREE.Color("#E5484D");

    for (let i = 0; i < particleCount; i++) {
      positions[i * 3] = (Math.random() - 0.5) * 24;
      positions[i * 3 + 1] = (Math.random() - 0.5) * 14;
      positions[i * 3 + 2] = (Math.random() - 0.5) * 26;

      const c = Math.random() > 0.45 ? amber : red;
      colors[i * 3] = c.r;
      colors[i * 3 + 1] = c.g;
      colors[i * 3 + 2] = c.b;
    }

    const particleGeo = new THREE.BufferGeometry();
    particleGeo.setAttribute("position", new THREE.BufferAttribute(positions, 3));
    particleGeo.setAttribute("color", new THREE.BufferAttribute(colors, 3));

    const particleMat = new THREE.PointsMaterial({
      size: 0.08,
      vertexColors: true,
      transparent: true,
      opacity: 0.75,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
    });
    const particles = new THREE.Points(particleGeo, particleMat);
    scene.add(particles);

    const tl = gsap.timeline({
      scrollTrigger: {
        trigger: "#cinematic-scroll-root",
        start: "top top",
        end: "bottom bottom",
        scrub: 1.2,
      },
    });

    tl.to(camera.position, { z: 8.5, y: 0.1, duration: 1, ease: "power1.inOut" }, 0)
      .to(robotLayer.scale, { x: 1.2, y: 1.2, duration: 1, ease: "power1.inOut" }, 0)
      .to(robotLayer.position, { x: 1.5, duration: 1, ease: "power1.inOut" }, 0)
      .to(camera.position, { z: 3.5, x: -0.7, duration: 1, ease: "power1.inOut" }, 1)
      .to(robotLayer.position, { x: 4.0, z: 4.8, duration: 1, ease: "power1.inOut" }, 1)
      .to(midLayer.position, { z: -1.5, duration: 1, ease: "none" }, 1)
      .to(camera.position, { z: -1.2, x: 0, y: -0.2, duration: 1, ease: "power1.inOut" }, 2)
      .to(farLayer.position, { z: -8, duration: 1, ease: "none" }, 2)
      .to(camera.position, { z: -3.5, x: 0.85, y: 0.25, duration: 1, ease: "power1.inOut" }, 3)
      .to(camera.rotation, { y: 0.12, duration: 1, ease: "power1.inOut" }, 3);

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
    const clock = new THREE.Clock();

    const animate = () => {
      rafId = requestAnimationFrame(animate);
      const elapsed = clock.getElapsedTime();

      mouse.x += (mouse.targetX - mouse.x) * 0.05;
      mouse.y += (mouse.targetY - mouse.y) * 0.05;

      robotLayer.rotation.y = mouse.x * 0.14;
      robotLayer.rotation.x = -mouse.y * 0.08;
      nearLayer.position.x = mouse.x * 0.6;
      nearLayer.position.y = mouse.y * 0.35;

      cursorLight.position.x = mouse.x * 6;
      cursorLight.position.y = mouse.y * 4;

      particles.rotation.y = elapsed * 0.025;
      particles.position.y = Math.sin(elapsed * 0.4) * 0.25;

      renderer.render(scene, camera);
    };
    animate();

    return () => {
      cancelAnimationFrame(rafId);
      window.removeEventListener("mousemove", onMouseMove);
      window.removeEventListener("resize", onResize);
      tl.kill();
      ScrollTrigger.getAll().forEach((st) => st.kill());
      planes.forEach((m) => {
        m.geometry.dispose();
        (m.material as THREE.Material).dispose();
      });
      particleGeo.dispose();
      particleMat.dispose();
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
      className="pointer-events-none fixed inset-0 z-0"
    >
      <div className="absolute inset-0 bg-[radial-gradient(circle_at_center,transparent_35%,rgba(11,16,32,0.85)_100%)]" />
    </div>
  );
}
