import os, shutil, re

total_trials = 20
total_configs = 1
all_names = ["5d"]
all_carrier_temps = [350]
all_seeds = [32245152, 95089688, 39860712, 49683112, 72444798, 54936457, 99105905, 92693318, 94180886, 90835227, 78973575, 55860128, 28135021, 44778564, 51652323, 49211439, 27233322, 82091207, 39836659, 65374963]
all_L = [495]


for i in range(total_configs):
    config_dir = f"sims/{all_names[i]}"
    os.makedirs(config_dir, exist_ok=True)
    for j in range(total_trials):
        trial_dir = f"{config_dir}/sim_{j+1}"
        os.makedirs(trial_dir, exist_ok=True)
        shutil.copytree('./base', trial_dir, dirs_exist_ok=True)

        seed = all_seeds[j]

        slurm_file = f"{trial_dir}/sb.water"
        lammps_file = f"{trial_dir}/in.water"

        #update slurm
        with open(slurm_file, 'r') as f:
            slurm_text = f.read()
        slurm_text = re.sub(r"\bNAME\b", f"{all_names[i]}_{j+1}", slurm_text)
        with open(slurm_file, 'w') as f:
            f.write(slurm_text)
    
        #update lammps
        with open(lammps_file, 'r') as f:
            lammps_text = f.read()
        lammps_text = re.sub(r"\bRL\b", str(all_L[i]), lammps_text)
        lammps_text = re.sub(r"\bRTAR\b", str(all_carrier_temps[i]), lammps_text)
        lammps_text = re.sub(r"\bRSEED\b", str(seed), lammps_text)
        lammps_text = re.sub(r"\bDUMPNAME\b", str(f"dump.{all_names[i]}_mW.lammpstrj"), lammps_text)
        with open(lammps_file, 'w') as f:
            f.write(lammps_text)


