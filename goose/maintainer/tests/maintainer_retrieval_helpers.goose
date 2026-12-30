import formats from "../../formats";
import gems from "../../gems";
import maintainer from "..";
import game from "../../game";
import storage from "../../storage";
import source from "../../source";
import profiling from "../../profiling";
import std;
import testing;

const game_data = "Skill:FireballPlayer\tname\t=Fireball\nSkill:FireballPlayer\tprimary\tStatSet:Fireball\nStatSet:Fireball\tstat\tStat:damage_fire\nStatSet:Fireball\tvalue\t=30\n";
const wiki_data = "Page:Fireball\tgame identity\tSkill:FireballPlayer\nPage:Fireball\ttranscludes\tTemplate:Item\nPage:Fireball\tgame identity unresolved\t=Historical\nTemplate:Item\ttranscluded from\tPage:Fireball\nPage:Fireball\trevision\t=42\nPage:Template:Item\trevision\t=13\n";
const proof = "Page:Fireball\tgame identity\tSkill:FireballPlayer\tFireball\t42\t5\tdirect\nPage:Fireball\ttranscludes\tTemplate:Item\tFireball\t42\t1\tdirect\nPage:Fireball\tgame identity unresolved\t=Historical\tFireball\t42\t2\tunresolved\nTemplate:Item\ttranscluded from\tPage:Fireball\tTemplate:Item\t13\t4\tcandidate\nPage:Fireball\trevision\t=42\tFireball\t42\t0\tdirect\nPage:Template:Item\trevision\t=13\tTemplate:Item\t13\t0\tdirect\n";
